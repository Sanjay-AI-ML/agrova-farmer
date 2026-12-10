"""PDDD Batch Prediction Script."""

import argparse
import json
import os
import sys
from pathlib import Path

import torch
from PIL import Image
from torchvision import transforms

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from model import load_pddd_checkpoint
import plant_disease_model as pdm


def main(args):
    device = torch.device(args.device if torch.cuda.is_available() else "cpu")
    data_transform = transforms.Compose([
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize([0.416, 0.468, 0.355], [0.210, 0.206, 0.213]),
    ])

    with open(args.class_indices, "r", encoding="utf-8") as f:
        class_indict = json.load(f)

    model = load_pddd_checkpoint(args.weights, arch=args.model_name, num_classes=len(class_indict), device=device)

    root = Path(args.data_path)
    assert root.exists(), f"Directory does not exist: {root}"

    exts = {".jpg", ".jpeg", ".png"}
    img_paths = sorted(p for p in root.rglob("*") if p.suffix.lower() in exts)
    if not img_paths:
        print(f"No images found under {root}")
        return

    results = []
    batch_size = max(1, args.batch_size)
    with torch.no_grad():
        for start in range(0, len(img_paths), batch_size):
            chunk = img_paths[start : start + batch_size]
            tensors = [data_transform(Image.open(p).convert("RGB")) for p in chunk]
            batch_tensor = torch.stack(tensors, dim=0).to(device)
            probs = torch.softmax(model(batch_tensor).cpu(), dim=1)
            top_probs, top_classes = torch.max(probs, dim=1)
            for p, prob, cls_idx in zip(chunk, top_probs.tolist(), top_classes.tolist()):
                fused = pdm.predict(p, model=model, top_k=1)[0]
                item = {
                    "image": str(p),
                    "pddd_class": class_indict.get(str(cls_idx), f"class_{cls_idx}"),
                    "pddd_prob": round(prob, 4),
                    "plantvillage_class": fused["class"],
                    "confidence": round(fused["confidence"], 4),
                }
                results.append(item)
                print(f"image: {p.name} | PDDD: {item['pddd_class']} ({prob:.3f}) | Crop: {fused['class']} ({fused['confidence']:.3f})")

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PDDD batch directory prediction")
    parser.add_argument("--data-path", type=str, default=str(_HERE.parent / "dist" / "assets"))
    parser.add_argument("--weights", type=str, default=str(_HERE / "shufflenet_v2_x0_5-model-63.pth"))
    parser.add_argument("--class-indices", type=str, default=str(_HERE / "class_indices.json"))
    parser.add_argument("--model-name", type=str, default="shufflenet_v2_x0_5")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--device", type=str, default="cuda:0")
    main(parser.parse_args())
