"""PDDD Evaluation & Single-Image Prediction Script."""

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
from my_dataset import MyDataSet
from utils import read_test_data, evaluate
import plant_disease_model as pdm


def main(args):
    device = torch.device(args.device if torch.cuda.is_available() else "cpu")
    data_transform = transforms.Compose([
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize([0.416, 0.468, 0.355], [0.210, 0.206, 0.213]),
    ])

    json_path = Path(args.class_indices)
    with open(json_path, "r", encoding="utf-8") as f:
        class_indict = json.load(f)

    if args.image:
        preds = pdm.predict(Path(args.image))
        raw_pddd = pdm.predict_pddd(Path(args.image))
        print(json.dumps({"predictions": preds, "pddd_raw_120": raw_pddd}, indent=2))
        return

    if args.data_path and os.path.exists(args.data_path):
        test_images_path, test_images_label, num_classes = read_test_data(args.data_path)
        test_dataset = MyDataSet(images_path=test_images_path, images_class=test_images_label, transform=data_transform)
        nw = min([os.cpu_count() or 0, args.batch_size if args.batch_size > 1 else 0, 4])
        test_loader = torch.utils.data.DataLoader(
            test_dataset, batch_size=args.batch_size, shuffle=False, num_workers=nw, collate_fn=test_dataset.collate_fn
        )
        model = load_pddd_checkpoint(args.weights, arch=args.model_name, num_classes=num_classes or len(class_indict), device=device)
        evaluate(model=model, data_loader=test_loader, device=device, epoch=1)
        return

    # Default quick check using PDDD torch.load(..., map_location=device)
    model = load_pddd_checkpoint(args.weights, arch=args.model_name, num_classes=len(class_indict), device=device)
    sample = _HERE.parent / "dist" / "assets" / "farm-landscape.png"
    if sample.exists():
        img = data_transform(Image.open(sample).convert("RGB")).unsqueeze(0).to(device)
        with torch.no_grad():
            probs = torch.softmax(torch.squeeze(model(img)).cpu(), dim=0)
            cls_idx = int(torch.argmax(probs).item())
        print(f"Loaded PDDD model ({len(class_indict)} classes) on {device}. Sample class: {class_indict[str(cls_idx)]} ({probs[cls_idx]:.3f})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PDDD single-image or test-set evaluation")
    parser.add_argument("--image", type=str, default=None, help="Path to a single leaf/crop image")
    parser.add_argument("--data-path", type=str, default=None, help="Directory with per-class subfolders")
    parser.add_argument("--weights", type=str, default=str(_HERE / "shufflenet_v2_x0_5-model-63.pth"))
    parser.add_argument("--class-indices", type=str, default=str(_HERE / "class_indices.json"))
    parser.add_argument("--model-name", type=str, default="shufflenet_v2_x0_5")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--device", type=str, default="cuda:0")
    main(parser.parse_args())
