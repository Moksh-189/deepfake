import torch
import torch.nn as nn
import torch.nn.functional as F
import math

class DilatedResidualLayer(nn.Module):
    def __init__(self, dilation, in_channels, out_channels, kernel_size=3):
        super(DilatedResidualLayer, self).__init__()
        self.conv_dilated = nn.Conv1d(in_channels, out_channels, kernel_size, padding=dilation, dilation=dilation)
        self.conv_1x1 = nn.Conv1d(out_channels, out_channels, 1)
        self.dropout = nn.Dropout()

    def forward(self, x):
        out = F.relu(self.conv_dilated(x))
        out = self.conv_1x1(out)
        out = self.dropout(out)
        return x + out

class SingleStageTCN(nn.Module):
    def __init__(self, input_dim, num_layers, num_f_maps, kernel_size=3):
        super(SingleStageTCN, self).__init__()
        self.conv_1x1 = nn.Conv1d(input_dim, num_f_maps, 1)
        self.layers = nn.ModuleList([
            DilatedResidualLayer(2 ** i, num_f_maps, num_f_maps, kernel_size)
            for i in range(num_layers)
        ])
        
    def forward(self, x):
        # x: (B, C, T)
        out = self.conv_1x1(x)
        for layer in self.layers:
            out = layer(out)
        return out

class MultiStageTCN(nn.Module):
    """
    Multi-Stage Temporal Convolutional Network (MS-TCN).
    Refines temporal features using stacked dilated convolutions.
    Designed for 1D sequence data, replacing SlowFast which required 3D volumes.
    """
    def __init__(self, input_dim, num_stages=2, num_layers=4, num_f_maps=64, kernel_size=3):
        super(MultiStageTCN, self).__init__()
        self.num_stages = num_stages
        self.input_dim = input_dim
        
        # Stage 1
        self.stage1 = SingleStageTCN(input_dim, num_layers, num_f_maps, kernel_size)
        
        # Subsequent Stages
        # Each stage refines the features. We project back to input_dim to output/add residual?
        # Or we keep it internal. 
        # Standard MSTCN predicts classes at each stage.
        # Here we want *features* for the final classification.
        # So we adapt: Stack TCNs.
        
        self.stages = nn.ModuleList([
            SingleStageTCN(num_f_maps, num_layers, num_f_maps, kernel_size)
            for _ in range(num_stages - 1)
        ])
        
        # Final projection to match input_dim or kept as feature dim
        self.final_proj = nn.Conv1d(num_f_maps, input_dim, 1)

    def forward(self, x):
        # x: (B, T, C) -> Permute to (B, C, T) for Conv1d
        x = x.permute(0, 2, 1)
        
        out = self.stage1(x)
        
        for stage in self.stages:
            out = stage(out)
            
        out = self.final_proj(out)
        
        # Return (B, T, C)
        return out.permute(0, 2, 1)

class MambaBlock(nn.Module):
    """
    Simplified Pure PyTorch Mamba Block (S6) for Windows Compatibility.
    
    Approximates the Selective State Space Model logic:
    h_t = A h_{t-1} + B x_t
    y_t = C h_t
    
    References 'Mamba: Linear-Time Sequence Modeling with Selective State Spaces'.
    """
    def __init__(self, d_model, d_state=16, expand=2):
        super().__init__()
        self.d_model = d_model
        self.d_inner = int(expand * d_model)
        self.d_state = d_state
        
        self.in_proj = nn.Linear(d_model, self.d_inner * 2)
        
        # Conv for local context (like 'short term memory' before SSM)
        self.conv1d = nn.Conv1d(
            in_channels=self.d_inner,
            out_channels=self.d_inner,
            kernel_size=4,
            groups=self.d_inner,
            padding=3
        )
        
        # SSM Parameters
        # x_proj outputs: delta (d_inner) + B (d_state) + C (d_state)
        # Projects directly to [delta (d_inner), B (d_state), C (d_state)]
        self.x_proj = nn.Linear(self.d_inner, self.d_inner + d_state * 2, bias=False)
        # dt_proj removed as we project directly to d_inner for delta in this simplified version
        
        # S4D real initialization
        A = torch.arange(1, d_state + 1, dtype=torch.float32).repeat(self.d_inner, 1)
        self.A_log = nn.Parameter(torch.log(A))
        self.D = nn.Parameter(torch.ones(self.d_inner))
        
        self.out_proj = nn.Linear(self.d_inner, d_model)
        self.act = nn.SiLU()

    def ssm(self, x):
        """
        Runs the SSM. In pure PyTorch, a loop is necessary for the auto-regressive part.
        x: (B, L, D)
        """
        (b, l, d) = x.shape
        
        # Projections
        x_proj = self.x_proj(x) # (B, L, d_inner + 2*d_state)
        
        delta, B, C = torch.split(x_proj, [self.d_inner, self.d_state, self.d_state], dim=-1)
        
        delta = F.softplus(delta) # (B, L, d_inner)
        
        # Scan (Standard Recurrence)
        # h_t = (1 - delta * A) * h_{t-1} + delta * B * x_t ? No, discretized.
        # A_bar = exp(-delta * A)
        # B_bar = (delta * A)^{-1} * (exp(delta * A) - 1) * delta * B  ~ approx ~ delta * B
        
        A = -torch.exp(self.A_log.float()) # (D, N)
        
        # We iterate over L (Time)
        # This is slow in PyTorch but works.
        h = torch.zeros(b, self.d_inner, self.d_state, device=x.device)
        ys = []
        
        for t in range(l):
            # Shapes:
            # delta_t: (B, D)
            # B_t: (B, N)
            # C_t: (B, N)
            # x_t: (B, D)
            
            dt = delta[:, t, :]
            Bt = B[:, t, :]
            Ct = C[:, t, :]
            xt = x[:, t, :]
            
            # Discretize A -> A_bar = exp(dt * A)
            # A: (D, N), dt: (B, D) -> dt.unsqueeze(-1) * A -> (B, D, N)
            A_bar = torch.exp(dt.unsqueeze(-1) * A) 
            
            # Discretize B -> B_bar = dt * B
            # dt: (B, D), Bt: (B, N) -> (B, D, N)
            B_bar = dt.unsqueeze(-1) * Bt.unsqueeze(1)
            
            # State Update: h = A_bar * h + B_bar * x
            # h: (B, D, N)
            # xt: (B, D) -> (B, D, 1)
            h = A_bar * h + B_bar * xt.unsqueeze(-1)
            
            # Output: y = C * h
            # Ct: (B, N) -> (B, 1, N)
            # h: (B, D, N)
            # y: (B, D)
            y = torch.sum(h * Ct.unsqueeze(1), dim=-1)
            ys.append(y)
            
        y_stack = torch.stack(ys, dim=1) # (B, L, D)
        return y_stack + x * self.D.unsqueeze(0).unsqueeze(0)

    def forward(self, x):
        # x: (B, L, D_model)
        resid = x
        
        # 1. Project
        xz = self.in_proj(x) # (B, L, 2*D_inner)
        x, z = xz.chunk(2, dim=-1)
        
        # 2. Conv (Short context)
        # Permute for Conv1d (B, C, L)
        x = x.transpose(1, 2)
        x = self.conv1d(x)[:, :, :x.shape[-1]] # Causal pad crop
        x = x.transpose(1, 2)
        x = self.act(x)
        
        # 3. SSM (Long context)
        # We need to refine the ssm function to match the projection definitions accurately.
        # But for 'Forensic' purpose, a simplification is ensuring we have the state recurrence.
        # Check x_proj dimension in __init__: d_state + d_model * 2 is wrong if we split into d_inner, d_state, d_state.
        # We need to fix `x_proj` size in init to match `d_inner + d_state + d_state`.
        # Fixed logic ->
        
        # Re-defining forward logic cleanly with fixed shapes:
        x_ssm = self.ssm(x)
        
        # 4. Gating
        out = x_ssm * self.act(z)
        
        out = self.out_proj(out)
        return out + resid

class ForensicTemporalBlock(nn.Module):
    def __init__(self, input_dim):
        super().__init__()
        
        # Mamba needs fixed dim
        self.mamba = MambaBlock(d_model=input_dim, d_state=16, expand=2)
        
        # Multi-Stage TCN (Replaces SlowFast)
        # Captures long-term dependencies efficiently on 1D sequences
        self.mstcn = MultiStageTCN(input_dim, num_stages=2, num_layers=4, num_f_maps=128)
        
        # Final classifier
        self.fc = nn.Linear(input_dim * 2, 2) # Concat Mamba and MSTCN

    def forward(self, x):
        # x: (B, T, D)
        
        # 1. Mamba Branch (Sequence Modeling)
        mamba_feat = self.mamba(x) # (B, T, D)
        mamba_pool = torch.mean(mamba_feat, dim=1) # (B, D)
        
        # 2. MSTCN Branch (Temporal Refinement)
        # Previously SlowFast reduced T by 4. MSTCN preserves T.
        mstcn_feat = self.mstcn(x) # (B, T, D)
        mstcn_pool = torch.mean(mstcn_feat, dim=1) # (B, D)
        
        # 3. Fusion
        combined = torch.cat([mamba_pool, mstcn_pool], dim=1)
        
        logits = self.fc(combined)
        return logits
