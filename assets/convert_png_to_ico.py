from PIL import Image

png_file = "assets/icon.png"
ico_file = "assets/icon.ico"

img = Image.open(png_file)

# Ukuran standar Windows icon
sizes = [(16,16), (32,32), (48,48), (64,64), (128,128), (256,256)]

img.save(ico_file, format="ICO", sizes=sizes)

print("Convert selesai:", ico_file)
