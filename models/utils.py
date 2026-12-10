"""PDDD training, dataset splitting, and evaluation utilities."""

import json
import os
import random
import sys
import torch


def read_split_data(root: str, val_rate: float = 0.2):
    random.seed(0)
    assert os.path.exists(root), f"dataset root: {root} does not exist."

    class_names = sorted(cla for cla in os.listdir(root) if os.path.isdir(os.path.join(root, cla)))
    class_indices = {k: v for v, k in enumerate(class_names)}

    train_images_path, train_images_label = [], []
    val_images_path, val_images_label = [], []
    supported = {".jpg", ".jpeg", ".png"}

    for cla in class_names:
        cla_path = os.path.join(root, cla)
        images = [
            os.path.join(root, cla, i)
            for i in os.listdir(cla_path)
            if os.path.splitext(i)[-1].lower() in supported
        ]
        image_class = class_indices[cla]
        val_path = set(random.sample(images, k=int(len(images) * val_rate)))
        for img_path in images:
            if img_path in val_path:
                val_images_path.append(img_path)
                val_images_label.append(image_class)
            else:
                train_images_path.append(img_path)
                train_images_label.append(image_class)

    return train_images_path, train_images_label, val_images_path, val_images_label, len(class_names)


def read_data(root: str):
    if os.path.isdir(os.path.join(root, "train")) and os.path.isdir(os.path.join(root, "val")):
        train_root = os.path.join(root, "train")
        val_root = os.path.join(root, "val")
        classes = sorted(cla for cla in os.listdir(train_root) if os.path.isdir(os.path.join(train_root, cla)))
        class_indices = {k: v for v, k in enumerate(classes)}
        supported = {".jpg", ".jpeg", ".png"}
        train_images_path, train_images_label = [], []
        val_images_path, val_images_label = [], []
        for cla in classes:
            image_class = class_indices[cla]
            for i in os.listdir(os.path.join(train_root, cla)):
                if os.path.splitext(i)[-1].lower() in supported:
                    train_images_path.append(os.path.join(train_root, cla, i))
                    train_images_label.append(image_class)
            val_dir = os.path.join(val_root, cla)
            if os.path.isdir(val_dir):
                for i in os.listdir(val_dir):
                    if os.path.splitext(i)[-1].lower() in supported:
                        val_images_path.append(os.path.join(val_dir, i))
                        val_images_label.append(image_class)
        return train_images_path, train_images_label, val_images_path, val_images_label, len(classes)

    return read_split_data(root)


def read_test_data(root: str):
    assert os.path.exists(root), f"dataset root: {root} does not exist."
    classes = sorted(cla for cla in os.listdir(root) if os.path.isdir(os.path.join(root, cla)))
    class_indices = {k: v for v, k in enumerate(classes)}
    test_images_path, test_images_label = [], []
    supported = {".jpg", ".jpeg", ".png"}
    for cla in classes:
        cla_dir = os.path.join(root, cla)
        for i in os.listdir(cla_dir):
            if os.path.splitext(i)[-1].lower() in supported:
                test_images_path.append(os.path.join(cla_dir, i))
                test_images_label.append(class_indices[cla])
    return test_images_path, test_images_label, len(classes)


def train_one_epoch(model, optimizer, data_loader, device, epoch):
    model.train()
    loss_function = torch.nn.CrossEntropyLoss()
    accu_loss = torch.zeros(1).to(device)
    accu_num = torch.zeros(1).to(device)
    optimizer.zero_grad()
    sample_num = 0
    steps = 0

    for step, (images, labels) in enumerate(data_loader):
        steps = step + 1
        sample_num += images.shape[0]
        pred = model(images.to(device))
        pred_classes = torch.max(pred, dim=1)[1]
        accu_num += torch.eq(pred_classes, labels.to(device)).sum()
        loss = loss_function(pred, labels.to(device))
        loss.backward()
        accu_loss += loss.detach()

        if not torch.isfinite(loss):
            print("WARNING: non-finite loss, ending training", loss)
            sys.exit(1)

        optimizer.step()
        optimizer.zero_grad()

    mean_loss = accu_loss.item() / max(1, steps)
    acc = accu_num.item() / max(1, sample_num)
    print(f"[train epoch {epoch}] loss: {mean_loss:.3f}, acc: {acc * 100:.2f}%")
    return mean_loss, acc


@torch.no_grad()
def evaluate(model, data_loader, device, epoch=0):
    model.eval()
    loss_function = torch.nn.CrossEntropyLoss()
    accu_num = torch.zeros(1).to(device)
    accu_loss = torch.zeros(1).to(device)
    sample_num = 0
    steps = 0

    for step, (images, labels) in enumerate(data_loader):
        steps = step + 1
        sample_num += images.shape[0]
        pred = model(images.to(device))
        pred_classes = torch.max(pred, dim=1)[1]
        accu_num += torch.eq(pred_classes, labels.to(device)).sum()
        loss = loss_function(pred, labels.to(device))
        accu_loss += loss

    mean_loss = accu_loss.item() / max(1, steps)
    acc = accu_num.item() / max(1, sample_num)
    print(f"[valid epoch {epoch}] loss: {mean_loss:.3f}, acc: {acc * 100:.2f}%")
    return mean_loss, acc
