
import zipfile
import os

def create_zip(source_dir, output_filename):
    with zipfile.ZipFile(output_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(source_dir):
            # Skip __pycache__ folders
            if '__pycache__' in root:
                continue
                
            for file in files:
                # Skip .pyc files or other unwanted files
                if file.endswith('.pyc'):
                    continue
                    
                file_path = os.path.join(root, file)
                # Calculate relative path from the *parent* of source_dir
                # so that the zip structure starts with 'backend/'
                # e.g. e:\CyberSecurity_Project\backend\main.py -> backend/main.py
                parent_dir = os.path.dirname(os.path.abspath(source_dir))
                arcname = os.path.relpath(file_path, parent_dir)
                
                # Force forward slashes for Linux/Kaggle compatibility
                arcname = arcname.replace(os.path.sep, '/')
                
                print(f"Adding {arcname}")
                zipf.write(file_path, arcname)

if __name__ == "__main__":
    # Assumes we are in the project root
    output_zip = 'backend_code.zip'
    if os.path.exists(output_zip):
        os.remove(output_zip)
        
    create_zip('backend', output_zip)
    print(f"Successfully created {output_zip} with forward slashes.")
