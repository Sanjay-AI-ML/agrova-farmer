"""PDDD model definitions & checkpoint loader (AlexNet, ResNet, ShuffleNet V2)."""

import torch
import torch.nn as nn
from torchvision import models as tv_models


def resnet34(num_classes: int = 120):
    return tv_models.resnet34(weights=None, num_classes=num_classes)


def resnet50(num_classes: int = 120):
    return tv_models.resnet50(weights=None, num_classes=num_classes)


def resnet101(num_classes: int = 120):
    return tv_models.resnet101(weights=None, num_classes=num_classes)


def alexnet(num_classes: int = 120):
    return tv_models.alexnet(weights=None, num_classes=num_classes)


def shufflenet_v2_x0_5(num_classes: int = 120):
    return tv_models.shufflenet_v2_x0_5(weights=None, num_classes=num_classes)


def load_pddd_checkpoint(weights_path: str, arch: str = "shufflenet_v2_x0_5", num_classes: int = 120, device=None):
    """Load PDDD pre-trained checkpoint via torch.load(..., map_location=device)."""
    if device is None:
        device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")

    ckpt = torch.load(weights_path, map_location=device, weights_only=False)
    if isinstance(ckpt, nn.Module):
        model = ckpt.to(device)
    else:
        sd = ckpt
        for key in ("state_dict", "model_state_dict", "model"):
            if isinstance(sd, dict) and key in sd:
                sd = sd[key]
        sd = {k.replace("module.", ""): v for k, v in sd.items()}

        builders = {
            "shufflenet_v2_x0_5": shufflenet_v2_x0_5,
            "resnet34": resnet34,
            "resnet50": resnet50,
            "resnet101": resnet101,
            "alexnet": alexnet,
        }
        builder = builders.get(arch, shufflenet_v2_x0_5)
        model = builder(num_classes=num_classes)

        model_dict = model.state_dict()
        compatible = {k: v for k, v in sd.items() if k in model_dict and model_dict[k].shape == v.shape}
        model_dict.update(compatible)
        model.load_state_dict(model_dict)
        model = model.to(device)

    model.eval()
    return model
