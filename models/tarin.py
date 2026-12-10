"""Compatibility entrypoint matching the PDDD documentation (`python tarin.py --num_classes 120 ...`)."""

import argparse
from train import main, _HERE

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
