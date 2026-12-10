"""PDDD Training script (supports --num_classes 120 --epochs 100 --batch-size 32)."""

import argparse
import os
from pathlib import Path

import torch
import torch.optim as optim
from torchvision import transforms

from model import load_pddd_checkpoint, shufflenet_v2_x0_5, resnet50, resnet101, alexnet
from my_dataset import MyDataSet
from utils import read_data, train_one_epoch, evaluate

_HERE = Path(__file__).resolve().parent


def main(args):
    device = torch.device(args.device if torch.cuda.is_available() else "cpu")
    weights_dir = _HERE / "weights"
    weights_dir.mkdir(parents=True, exist_ok=True)

    train_images_path, train_images_label, val_images_path, val_images_label, detected_classes = read_data(args.data_path)
    num_classes = args.num_classes or detected_classes

    data_transform = {
        "train": transforms.Compose([
            transforms.RandomResizedCrop(224),
            transforms.RandomHorizontalFlip(),
            transforms.ToTensor(),
            transforms.Normalize([0.416, 0.468, 0.355], [0.210, 0.206, 0.213]),
        ]),
        "val": transforms.Compose([
            transforms.Resize(256),
            transforms.CenterCrop(224),
            transforms.ToTensor(),
            transforms.Normalize([0.416, 0.468, 0.355], [0.210, 0.206, 0.213]),
        ]),
    }

    train_dataset = MyDataSet(images_path=train_images_path, images_class=train_images_label, transform=data_transform["train"])
    val_dataset = MyDataSet(images_path=val_images_path, images_class=val_images_label, transform=data_transform["val"])

    nw = min([os.cpu_count() or 0, args.batch_size if args.batch_size > 1 else 0, 4])
    train_loader = torch.utils.data.DataLoader(
        train_dataset, batch_size=args.batch_size, shuffle=True, num_workers=nw, collate_fn=train_dataset.collate_fn
    )
    val_loader = torch.utils.data.DataLoader(
        val_dataset, batch_size=args.batch_size, shuffle=False, num_workers=nw, collate_fn=val_dataset.collate_fn
    )

    if args.weights and os.path.exists(args.weights):
        model = load_pddd_checkpoint(args.weights, arch=args.model_name, num_classes=num_classes, device=device)
    else:
        builders = {"shufflenet_v2_x0_5": shufflenet_v2_x0_5, "resnet50": resnet50, "resnet101": resnet101, "alexnet": alexnet}
        model = builders.get(args.model_name, shufflenet_v2_x0_5)(num_classes=num_classes).to(device)

    params = [p for p in model.parameters() if p.requires_grad]
    optimizer = optim.Adam(params, lr=args.lr)

    best_acc = 0.0
    for epoch in range(args.epochs):
        train_one_epoch(model=model, optimizer=optimizer, data_loader=train_loader, device=device, epoch=epoch)
        _, val_acc = evaluate(model=model, data_loader=val_loader, device=device, epoch=epoch)
        if val_acc >= best_acc:
            best_acc = val_acc
            save_path = weights_dir / f"{args.model_name}-model-{epoch}.pth"
            torch.save(model.state_dict(), save_path)
            print(f"Saved best checkpoint ({best_acc:.3f}) -> {save_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train PDDD plant disease model")
    parser.add_argument("--num_classes", type=int, default=120)
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=0.001)
    parser.add_argument("--data-path", type=str, required=True, help="Path to dataset directory")
    parser.add_argument("--model-name", default="shufflenet_v2_x0_5")
    parser.add_argument("--weights", type=str, default=str(_HERE / "shufflenet_v2_x0_5-model-63.pth"))
    parser.add_argument("--device", default="cuda:0")
    main(parser.parse_args())
