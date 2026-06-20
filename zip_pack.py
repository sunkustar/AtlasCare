import zipfile
import os

zip_name = 'atlascare_submission.zip'
files_to_zip = [
    'main.py',
    'agent.py',
    'db.py',
    'test_journeys.py',
    'test_journeys_live.py',
    'run_live_demo.py',
    'mock_run.py',
    'requirements.txt',
    'README.md'
]
dirs_to_zip = [
    'data',
    'docs'
]

# If zip exists, remove it first to ensure clean creation
if os.path.exists(zip_name):
    os.remove(zip_name)

with zipfile.ZipFile(zip_name, 'w', zipfile.ZIP_DEFLATED) as zipf:
    # Add files
    for file in files_to_zip:
        if os.path.exists(file):
            print(f"Adding file: {file}")
            zipf.write(file)
    # Add directories
    for d in dirs_to_zip:
        if os.path.exists(d):
            for root, dirs, files in os.walk(d):
                for file in files:
                    file_path = os.path.join(root, file)
                    arcname = os.path.relpath(file_path, start=os.getcwd())
                    print(f"Adding dir file: {file_path} as {arcname}")
                    zipf.write(file_path, arcname)

print("Done zipping!")
