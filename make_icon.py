from PIL import Image, ImageDraw, ImageFont

size = 512
img = Image.new("RGBA", (size, size), (14, 19, 28, 255))
draw = ImageDraw.Draw(img)

draw.rounded_rectangle([24, 24, 488, 488], radius=110, outline=(38, 217, 130, 255), width=18)

draw.rectangle([95, 290, 145, 410], fill=(220, 65, 65, 180))
draw.rectangle([185, 220, 235, 410], fill=(38, 217, 130, 200))
draw.rectangle([275, 165, 325, 410], fill=(38, 217, 130, 220))
draw.rectangle([365, 110, 415, 410], fill=(245, 195, 55, 235))

try:
    font = ImageFont.truetype("arialbd.ttf", 150)
except Exception:
    font = ImageFont.load_default()

draw.text((125, 175), "J12", fill=(255, 255, 255, 255), font=font)
img.save("icon.png")
print("Saved custom icon.png!")
