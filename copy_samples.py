import os
import shutil

source = r"C:\Users\DELL\Downloads\archive\AxonLabs_Diverse Selfie & ID Photo Dataset - samples"
dest   = r"C:\Users\DELL\Downloads\passport-photo-app\data\passport_samples"

os.makedirs(dest, exist_ok=True)

images = []

# walk through all subfolders recursively
for root, dirs, files in os.walk(source):
    for f in files:
        if f.lower().endswith(('.jpg', '.jpeg', '.png')):
            images.append(os.path.join(root, f))

print("Total images found:", len(images))

# copy first 25 with unique names
for i, f in enumerate(images[:25], start=1):
    folder_name = os.path.basename(os.path.dirname(f))   # parent folder name
    new_name = f"{folder_name}_{i}{os.path.splitext(f)[1]}"
    shutil.copy(f, os.path.join(dest, new_name))

print(f"✅ Copied {min(25, len(images))} images into passport_samples/")
