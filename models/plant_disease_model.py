"""Unified 63-Crop Disease Analysis Engine (Model 1) - PDDD-PreTrain + OpenCLIP.

Supports all 63 crop categories defined in models/crops_63.json:
  1. Loads PDDD pre-trained ShuffleNet V2 x0.5 (120 classes) via torch.load(..., map_location=device)
     with official PDDD normalization ([0.416, 0.468, 0.355], [0.210, 0.206, 0.213]).
  2. Evaluates OpenCLIP ViT-B-32 embeddings uniformly across all 63 crops (fruits, leaves,
     tubers, cobs/ears, pods, and berry clusters).
  3. Assesses image domain clarity & uncertainty before predicting (avoids random assumptions).
  4. Classifies Healthy vs. Diseased, assesses symptom category & severity (Low/Moderate/High),
     explains visible observations & possible causes, counts detected crop instances vs.
     diseased instances, and outputs preventive & treatment recommendations.
"""

import json
import os
from collections import deque
from pathlib import Path
from typing import List, Dict, Any, Optional

_HERE = Path(__file__).resolve().parent
_CKPT_PATH = _HERE / "shufflenet_v2_x0_5-model-63.pth"
_LABELS_PATH = _HERE / "labels.json"
_CLASS_INDICES_PATH = _HERE / "class_indices.json"
_CROPS_63_PATH = _HERE / "crops_63.json"

with open(_LABELS_PATH, "r", encoding="utf-8") as f:
    CLASSES: List[str] = json.load(f)

if _CLASS_INDICES_PATH.exists():
    with open(_CLASS_INDICES_PATH, "r", encoding="utf-8") as f:
        PDDD_CLASS_INDICES: Dict[str, str] = json.load(f)
else:
    PDDD_CLASS_INDICES = {str(i): c for i, c in enumerate(CLASSES)}

with open(_CROPS_63_PATH, "r", encoding="utf-8") as f:
    CROPS_63: List[Dict[str, Any]] = json.load(f)

IMG_SIZE = 224
RESIZE_SIZE = 256
# PDDD-PreTrain dataset channel statistics (from pd.dd.samlab.cn/m/Pre-training-model/Code.zip)
NORM_MEAN = [0.416, 0.468, 0.355]
NORM_STD = [0.210, 0.206, 0.213]

# Maps PDDD 120-class prefixes to crop IDs in crops_63.json
_PDDD_PREFIX_TO_CROP_ID = {
    "gauva": "guava",
    "soyabean": "soybean",
    "alstonia": "alstonia_scholaris",
    "pongamia": "pongamia_pinnata",
}

PDDD_TO_PLANTVILLAGE: Dict[str, str] = {
    "apple_scab": "Apple___Apple_scab",
    "apple_black_rot": "Apple___Black_rot",
    "apple_cedar_apple_rust": "Apple___Cedar_apple_rust",
    "apple_rust": "Apple___Cedar_apple_rust",
    "apple_healthy": "Apple___healthy",
    "apple_frog_eye_leaf_spot": "Apple___Black_rot",
    "apple_powdery_mildew": "Apple___Apple_scab",
    "apple_complex": "Apple___Apple_scab",
    "blueberry_healthy": "Blueberry___healthy",
    "cherry_powdery_mildew": "Cherry_(including_sour)___Powdery_mildew",
    "cherry_healthy": "Cherry_(including_sour)___healthy",
    "corn_gray_leaf_spot": "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot",
    "corn_common_rust": "Corn_(maize)___Common_rust_",
    "corn_northern_leaf_blight": "Corn_(maize)___Northern_Leaf_Blight",
    "corn_blight": "Corn_(maize)___Northern_Leaf_Blight",
    "corn_healthy": "Corn_(maize)___healthy",
    "grape_black_rot": "Grape___Black_rot",
    "grape_black_measles": "Grape___Esca_(Black_Measles)",
    "grape_leaf_blight": "Grape___Leaf_blight_(Isariopsis_Leaf_Spot)",
    "grape_healthy": "Grape___healthy",
    "orange_haunglongbing": "Orange___Haunglongbing_(Citrus_greening)",
    "citrus_greening": "Orange___Haunglongbing_(Citrus_greening)",
    "peach_bacterial_spot": "Peach___Bacterial_spot",
    "peach_healthy": "Peach___healthy",
    "pepper_bacterial_spot": "Pepper,_bell___Bacterial_spot",
    "pepper_healthy": "Pepper,_bell___healthy",
    "potato_early_blight": "Potato___Early_blight",
    "potato_late_blight": "Potato___Late_blight",
    "potato_healthy": "Potato___healthy",
    "raspberry_healthy": "Raspberry___healthy",
    "soyabean_healthy": "Soybean___healthy",
    "squash_powdery_mildew": "Squash___Powdery_mildew",
    "strawberry_leaf_scorch": "Strawberry___Leaf_scorch",
    "strawberry_healthy": "Strawberry___healthy",
    "tomato_bacterial_spot": "Tomato___Bacterial_spot",
    "tomato_early_blight": "Tomato___Early_blight",
    "tomato_late_blight": "Tomato___Late_blight",
    "tomato_leaf_mold": "Tomato___Leaf_Mold",
    "tomato_septoria_leaf_spot": "Tomato___Septoria_leaf_spot",
    "tomato_spider_mites": "Tomato___Spider_mites Two-spotted_spider_mite",
    "tomato_target_spot": "Tomato___Target_Spot",
    "tomato_yellow_leaf_curl_virus": "Tomato___Tomato_Yellow_Leaf_Curl_Virus",
    "tomato_mosaic_virus": "Tomato___Tomato_mosaic_virus",
    "tomato_healthy": "Tomato___healthy",
}

_CROP_ID_TO_PV = {
    "apple": "Apple",
    "blueberry": "Blueberry",
    "cherry": "Cherry_(including_sour)",
    "corn": "Corn_(maize)",
    "grape": "Grape",
    "orange": "Orange",
    "peach": "Peach",
    "pepper": "Pepper,_bell",
    "potato": "Potato",
    "raspberry": "Raspberry",
    "soybean": "Soybean",
    "squash": "Squash",
    "strawberry": "Strawberry",
    "tomato": "Tomato",
}

_DOMAIN_PROMPTS = [
    "a photograph of a plant, leaf, fruit, vegetable, tuber, or agricultural crop",
    "a photograph of a machine, robot vehicle, text document, screenshot, or abstract object with no crops",
]

_GEN_HEALTHY_PROMPTS = [
    "healthy unblemished green leaf or clean fresh edible harvest",
    "normal healthy vibrant foliage or ripe intact fruit without rot",
]

_GEN_DISEASED_PROMPTS = [
    "diseased leaf or rotting crop showing dark spots blight rust mildew or mold",
    "bruised decaying mushy fermented brown or split rotten fruit crop with fungal rot",
]

_SYMPTOM_DEFS = [
    (
        "fungal_rot",
        "Fungal Rot / Blight",
        "a photo showing severe fungal rot, soft brown decay, sunken lesions, shriveled wrinkled skin, or fuzzy mold",
        "Visible dark necrotic lesions, soft sunken decay, or mold colonization on tissue surface.",
        "Fungal or oomycete pathogens thriving under high moisture or post-harvest bruising.",
    ),
    (
        "leaf_spot_scab",
        "Leaf Spot / Surface Scab",
        "a photo showing circular dark brown spots, scab lesions, craters, holes, or necrotic blight",
        "Distinct dark brown or olive circular lesions, scabbing, or cratered spots across surface.",
        "Fungal or bacterial spotting pathogen spread via rain splash or contaminated residue.",
    ),
    (
        "powdery_mildew",
        "Powdery Mildew",
        "a photo showing white powdery mildew fungal coating on leaf or fruit surface",
        "Powdery white or greyish fungal mycelium patches covering upper tissue surfaces.",
        "Erysiphales powdery mildew fungi favored by warm dry days and humid nights.",
    ),
    (
        "rust_pustules",
        "Rust / Pustular Blight",
        "a photo showing orange or reddish-brown rust pustules scattered on foliage or crop",
        "Raised reddish-brown, cinnamon, or orange pustules scattered over tissue.",
        "Pucciniales rust fungi dispersed by wind-borne spores.",
    ),
    (
        "chlorosis_virus",
        "Chlorosis / Mosaic / Yellowing",
        "a photo showing yellowing, blotchy mottling, nutrient stress, or curled virus-infected leaves",
        "Yellowing (chlorosis), mottling, upward leaf curling, or uneven mosaic discoloration.",
        "Sap-sucking insect vectors (whitefly/aphid/psyllid) or systemic viral/nutrient disorder.",
    ),
]

_CLIP_BUNDLE = None


def _get_clip_bundle(device):
    """Lazily load OpenCLIP ViT-B-32 and precompute embeddings across all 63 crop categories."""
    global _CLIP_BUNDLE
    if _CLIP_BUNDLE is not None:
        return _CLIP_BUNDLE

    try:
        import open_clip
        import torch

        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        try:
            clip_model, _, preprocess = open_clip.create_model_and_transforms(
                "ViT-B-32", pretrained="laion2b_s34b_b79k"
            )
        except Exception:
            os.environ.pop("HF_HUB_OFFLINE", None)
            clip_model, _, preprocess = open_clip.create_model_and_transforms(
                "ViT-B-32", pretrained="laion2b_s34b_b79k"
            )

        tokenizer = open_clip.get_tokenizer("ViT-B-32")
        clip_model = clip_model.to(device).eval()

        with torch.no_grad():
            form_texts, form_crop_idx = [], []
            for ci, crop_obj in enumerate(CROPS_63):
                for form_desc in crop_obj["forms"]:
                    form_texts.append(f"a close-up photo of {form_desc}")
                    form_crop_idx.append(ci)

            form_feat = clip_model.encode_text(tokenizer(form_texts).to(device))
            form_feat = form_feat / form_feat.norm(dim=-1, keepdim=True)

            dom_feat = clip_model.encode_text(tokenizer(_DOMAIN_PROMPTS).to(device))
            dom_feat = dom_feat / dom_feat.norm(dim=-1, keepdim=True)

            gen_h_feat = clip_model.encode_text(tokenizer(_GEN_HEALTHY_PROMPTS).to(device))
            gen_h_feat = gen_h_feat / gen_h_feat.norm(dim=-1, keepdim=True)

            gen_d_feat = clip_model.encode_text(tokenizer(_GEN_DISEASED_PROMPTS).to(device))
            gen_d_feat = gen_d_feat / gen_d_feat.norm(dim=-1, keepdim=True)

            sym_feat = clip_model.encode_text(tokenizer([s[2] for s in _SYMPTOM_DEFS]).to(device))
            sym_feat = sym_feat / sym_feat.norm(dim=-1, keepdim=True)

        _CLIP_BUNDLE = {
            "model": clip_model,
            "preprocess": preprocess,
            "tokenizer": tokenizer,
            "form_crop_idx": form_crop_idx,
            "form_feat": form_feat,
            "dom_feat": dom_feat,
            "gen_h_feat": gen_h_feat,
            "gen_d_feat": gen_d_feat,
            "sym_feat": sym_feat,
            "crop_hd_cache": {},
        }
        return _CLIP_BUNDLE
    except Exception:
        return None


def get_device(device: Optional[str] = None):
    import torch

    if device:
        return torch.device(device)
    return torch.device("cuda:0" if torch.cuda.is_available() else "cpu")


def load_model(
    checkpoint_path: Optional[Path] = None,
    num_classes: int = len(PDDD_CLASS_INDICES),
    device: Optional[str] = None,
):
    """Load PDDD pre-trained ShuffleNet V2 x0.5 (or full nn.Module) via torch.load(..., map_location=device)."""
    import torch
    import torch.nn as nn
    from torchvision.models import shufflenet_v2_x0_5

    dev = get_device(device)
    path = Path(checkpoint_path) if checkpoint_path else _CKPT_PATH
    ckpt = torch.load(path, map_location=dev, weights_only=False)

    if isinstance(ckpt, nn.Module):
        model = ckpt.to(dev)
    else:
        sd = ckpt
        for k in ("state_dict", "model_state_dict", "model"):
            if isinstance(sd, dict) and k in sd:
                sd = sd[k]
        sd = {k.replace("module.", ""): v for k, v in sd.items()}
        out_features = sd["fc.weight"].shape[0] if "fc.weight" in sd else num_classes
        model = shufflenet_v2_x0_5(weights=None, num_classes=out_features)
        model.load_state_dict(sd, strict=False)
        model = model.to(dev)

    model.eval()
    return model


def get_pddd_transform():
    from torchvision import transforms as T

    return T.Compose(
        [
            T.Resize(RESIZE_SIZE),
            T.CenterCrop(IMG_SIZE),
            T.ToTensor(),
            T.Normalize(NORM_MEAN, NORM_STD),
        ]
    )


def export_onnx(
    output_path: Path,
    checkpoint_path: Optional[Path] = None,
    opset_version: int = 17,
):
    import torch

    model = load_model(checkpoint_path, device="cpu")
    model.cpu().eval()
    dummy_input = torch.randn(1, 3, IMG_SIZE, IMG_SIZE)

    torch.onnx.export(
        model,
        dummy_input,
        str(output_path),
        input_names=["image"],
        output_names=["logits"],
        opset_version=opset_version,
        dynamic_axes={"image": {0: "batch"}, "logits": {0: "batch"}},
    )
    return output_path


def _open_rgb(image_source):
    import io
    from PIL import Image

    if isinstance(image_source, Image.Image):
        return image_source.convert("RGB")
    if isinstance(image_source, (bytes, bytearray)):
        return Image.open(io.BytesIO(image_source)).convert("RGB")
    return Image.open(image_source).convert("RGB")


def _count_crop_instances(img, is_diseased: bool) -> Dict[str, Any]:
    """Estimate number of detected crop/plant instances vs. diseased instances."""
    import numpy as np

    small = np.array(img.convert("RGB").resize((112, 112))).astype(float)
    r, g, b = small[:, :, 0], small[:, :, 1], small[:, :, 2]

    white_bg = (r > 235) & (g > 235) & (b > 235)
    black_bg = (r < 22) & (g < 22) & (b < 22)
    sky_bg = (b > 135) & (b > r + 15) & (b > g + 10)
    fg = ~(white_bg | black_bg | sky_bg)

    if float(fg.mean()) < 0.03:
        return {
            "detectedPlants": 0,
            "diseasedCount": 0,
            "healthyCount": 0,
            "lesionAreaPercent": 0.0,
            "note": "No distinct plant/crop foreground region separated.",
        }

    # Erode 1px to separate lightly touching fruits/leaves
    padded = np.pad(fg, 1, mode="constant", constant_values=False)
    eroded = (
        padded[1:-1, 1:-1]
        & padded[:-2, 1:-1]
        & padded[2:, 1:-1]
        & padded[1:-1, :-2]
        & padded[1:-1, 2:]
    )

    h, w = eroded.shape
    visited = np.zeros_like(eroded, dtype=bool)
    min_pixels = int(h * w * 0.025)
    components = []

    for y in range(h):
        for x in range(w):
            if eroded[y, x] and not visited[y, x]:
                q = deque([(y, x)])
                visited[y, x] = True
                pts = []
                while q:
                    cy, cx = q.popleft()
                    pts.append((cy, cx))
                    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and eroded[ny, nx] and not visited[ny, nx]:
                            visited[ny, nx] = True
                            q.append((ny, nx))
                if len(pts) >= min_pixels:
                    components.append(pts)

    total = max(1, min(12, len(components)))

    # Measure overall necrotic/lesion fraction on foreground
    fg_r, fg_g, fg_b = r[fg], g[fg], b[fg]
    lesion_mask = (
        ((fg_r < 95) & (fg_g < 85) & (fg_b < 75))
        | ((fg_r > fg_g * 1.18) & (fg_b < 85) & (fg_r < 170))
        | ((fg_r > 155) & (fg_g > 155) & (fg_b < 85))
    )
    lesion_pct = round(float(lesion_mask.mean()) * 100.0, 1)

    if not is_diseased:
        return {
            "detectedPlants": total,
            "diseasedCount": 0,
            "healthyCount": total,
            "lesionAreaPercent": lesion_pct,
            "note": f"{total} crop/plant instance(s) detected; 0 show visible disease damage.",
        }

    diseased_comp = 0
    for pts in components[:total]:
        ys, xs = zip(*pts)
        pr, pg, pb = r[ys, xs], g[ys, xs], b[ys, xs]
        comp_lesions = (
            ((pr < 95) & (pg < 85) & (pb < 75))
            | ((pr > pg * 1.18) & (pb < 85) & (pr < 170))
            | ((pr > 155) & (pg > 155) & (pb < 85))
        )
        if float(comp_lesions.mean()) > 0.05:
            diseased_comp += 1

    if diseased_comp == 0:
        diseased_comp = total if total == 1 else max(1, total // 2)

    diseased_comp = min(total, diseased_comp)
    healthy_comp = max(0, total - diseased_comp)

    return {
        "detectedPlants": total,
        "diseasedCount": diseased_comp,
        "healthyCount": healthy_comp,
        "lesionAreaPercent": lesion_pct,
        "note": f"{total} crop/plant instance(s) detected; {diseased_comp} affected by disease symptoms.",
    }


def predict_pddd(image_source, model=None, top_k: int = 3) -> List[Dict[str, Any]]:
    """Run raw 120-class PDDD inference using official PDDD class_indices.json."""
    import torch

    if model is None:
        model = load_model()

    dev = next(model.parameters()).device
    img = _open_rgb(image_source)
    tensor = get_pddd_transform()(img).unsqueeze(0).to(dev)

    with torch.no_grad():
        logits = model(tensor)[0].cpu()
        probs = torch.softmax(logits, dim=0)

    top = probs.topk(min(top_k, len(probs)))
    return [
        {
            "index": int(idx),
            "class": PDDD_CLASS_INDICES.get(str(idx), f"class_{idx}"),
            "confidence": float(conf),
        }
        for idx, conf in zip(top.indices.tolist(), top.values.tolist())
    ]


def analyze_crop(image_source, model=None) -> Dict[str, Any]:
    """Run unified 63-crop identification, health detection, disease analysis, and instance counting."""
    import torch

    if model is None:
        model = load_model()

    dev = next(model.parameters()).device
    img = _open_rgb(image_source)

    # 1. Run PDDD 120-class neural network
    tensor = get_pddd_transform()(img).unsqueeze(0).to(dev)
    with torch.no_grad():
        nn_out_120 = model(tensor)[0].cpu()
        nn_probs_120 = torch.softmax(nn_out_120, dim=0)

    raw_top_idx = int(torch.argmax(nn_probs_120).item())
    pddd_top = {
        "index": raw_top_idx,
        "class": PDDD_CLASS_INDICES.get(str(raw_top_idx), f"class_{raw_top_idx}"),
        "confidence": float(nn_probs_120[raw_top_idx].item()),
    }

    # Aggregate PDDD probability per 63-crop ID
    crop_id_list = [c["id"] for c in CROPS_63]
    pddd_crop_scores = torch.zeros(len(CROPS_63), dtype=torch.float32)
    for idx in range(len(nn_probs_120)):
        pddd_cls = PDDD_CLASS_INDICES.get(str(idx), "")
        prefix = pddd_cls.split("_")[0]
        cid = _PDDD_PREFIX_TO_CROP_ID.get(prefix, prefix)
        if cid in crop_id_list:
            pddd_crop_scores[crop_id_list.index(cid)] += nn_probs_120[idx]

    clip_bundle = _get_clip_bundle(dev)
    if clip_bundle is None:
        # Offline fallback purely from PDDD 120-class ShuffleNet V2
        best_ci = int(torch.argmax(pddd_crop_scores).item())
        crop_obj = CROPS_63[best_ci]
        crop_conf = float(pddd_crop_scores[best_ci].item())
        is_healthy = "healthy" in pddd_top["class"].lower()
        uncertain = crop_conf < 0.25
        is_diseased = (not is_healthy) and (not uncertain)
        counts = _count_crop_instances(img, is_diseased) if not uncertain else {"detectedPlants": 0, "diseasedCount": 0, "healthyCount": 0, "lesionAreaPercent": 0.0, "note": "Image unclear."}
        return _build_response(crop_obj, crop_conf, [], uncertain, is_diseased, 1.0 - crop_conf if is_diseased else crop_conf, _SYMPTOM_DEFS[0], counts, pddd_top)

    clip_model = clip_bundle["model"]
    tokenizer = clip_bundle["tokenizer"]
    with torch.no_grad():
        img_in = clip_bundle["preprocess"](img).unsqueeze(0).to(dev)
        img_feat = clip_model.encode_image(img_in)
        img_feat = img_feat / img_feat.norm(dim=-1, keepdim=True)

        # Check plant/crop presence
        dom_probs = (100.0 * img_feat @ clip_bundle["dom_feat"].T).softmax(dim=-1)[0].cpu()
        is_plant_prob = float(dom_probs[0].item())

        # Score all 63 crops uniformly
        form_sims = (100.0 * img_feat @ clip_bundle["form_feat"].T)[0].cpu()
        crop_scores = torch.full((len(CROPS_63),), -1e9)
        for fi, ci in enumerate(clip_bundle["form_crop_idx"]):
            if form_sims[fi] > crop_scores[ci]:
                crop_scores[ci] = form_sims[fi]

        # Mildly reinforce with PDDD crop probabilities for trained PDDD species
        crop_logits = crop_scores + pddd_crop_scores * 1.2
        crop_probs = crop_logits.softmax(dim=-1)

        top3_crop_vals, top3_crop_idxs = crop_probs.topk(3)
        top_ci = int(top3_crop_idxs[0].item())
        crop_obj = CROPS_63[top_ci]
        crop_conf = float(top3_crop_vals[0].item())
        top3_crops = [
            {
                "id": CROPS_63[i]["id"],
                "name": CROPS_63[i]["name"],
                "prob": float(v),
                "percent": f"{v * 100:.1f}%",
            }
            for i, v in zip(top3_crop_idxs.tolist(), top3_crop_vals.tolist())
        ]

        # Healthy vs Diseased check combining generic + crop-specific prompts
        cname = crop_obj["name"]
        cache = clip_bundle["crop_hd_cache"]
        if cname not in cache:
            ch = clip_model.encode_text(tokenizer([
                f"healthy unblemished fresh clean {cname} leaf or fruit with no rot or spots",
                f"vibrant disease-free {cname} plant without blight mold or lesions",
            ]).to(dev))
            ch = ch / ch.norm(dim=-1, keepdim=True)
            cd = clip_model.encode_text(tokenizer([
                f"spoilt rotten bruised decayed moldy or fermented {cname} with rot or dark spots",
                f"diseased {cname} crop with blight spots craters mildew rust or yellowing",
            ]).to(dev))
            cd = cd / cd.norm(dim=-1, keepdim=True)
            cache[cname] = (ch, cd)
        else:
            ch, cd = cache[cname]

        h_score = 0.75 * (100.0 * img_feat @ clip_bundle["gen_h_feat"].T)[0].mean().cpu() + 0.25 * (100.0 * img_feat @ ch.T)[0].mean().cpu()
        d_score = 0.75 * (100.0 * img_feat @ clip_bundle["gen_d_feat"].T)[0].mean().cpu() + 0.25 * (100.0 * img_feat @ cd.T)[0].mean().cpu()
        hd_probs = torch.stack([h_score, d_score]).softmax(dim=-1)
        p_healthy = float(hd_probs[0].item())
        p_diseased = float(hd_probs[1].item())

        sym_probs = (100.0 * img_feat @ clip_bundle["sym_feat"].T).softmax(dim=-1)[0].cpu()
        sym_idx = int(torch.argmax(sym_probs).item())
        sym_def = _SYMPTOM_DEFS[sym_idx]

    uncertain = (is_plant_prob < 0.45) or (crop_conf < 0.22)
    is_diseased = (p_diseased > p_healthy) and not uncertain
    health_conf = p_diseased if is_diseased else p_healthy
    counts = _count_crop_instances(img, is_diseased) if not uncertain else {
        "detectedPlants": 0,
        "diseasedCount": 0,
        "healthyCount": 0,
        "lesionAreaPercent": 0.0,
        "note": "Image appears unclear or does not contain a recognizable crop specimen.",
    }

    return _build_response(crop_obj, crop_conf, top3_crops, uncertain, is_diseased, health_conf, sym_def, counts, pddd_top, is_plant_prob)


def _build_response(crop_obj, crop_conf, top3_crops, uncertain, is_diseased, health_conf, sym_def, counts, pddd_top, is_plant_prob=1.0):
    sym_id, sym_label, _, sym_obs, sym_cause = sym_def
    cname = crop_obj["name"]

    if uncertain:
        health_status = "Uncertain"
        disease_name = "Inconclusive — Image Unclear or Unsupported Subject"
        severity = "Indeterminate"
        symptoms = "Unable to reliably isolate crop foliage, fruit, or lesion structures with sufficient confidence."
        causes = "Low visibility, heavy blur/glare, non-agricultural subject, or unverified plant angle."
        preventive = [
            "Capture a clear, well-lit close-up of the crop leaf, fruit, or tuber against a clean background.",
            "Avoid blurry motion, heavy shadows, or distant mixed scenes.",
        ]
        treatments = [
            "Do not apply chemical sprays based on an uncertain reading.",
            "Re-upload a sharper photo or consult a local agriculture extension officer.",
        ]
        pv_class = "Tomato___Early_blight"
    elif not is_diseased:
        health_status = "Healthy"
        disease_name = f"{cname} — Healthy"
        severity = "None"
        symptoms = f"Healthy {cname.lower()} tissue with intact structure and no visible fungal rot, blight spots, mold, or severe chlorosis."
        causes = "Normal healthy crop condition with no active pathogen symptoms detected."
        preventive = [
            "Maintain balanced irrigation and avoid prolonged leaf wetness during irrigation.",
            "Inspect lower leaves and fruit weekly for early signs of spotting or pest activity.",
            "Keep field sanitation clear of weeds and decaying crop residue.",
        ]
        treatments = [
            "No chemical treatment or spray required.",
            "Continue routine crop monitoring.",
        ]
        pv_prefix = _CROP_ID_TO_PV.get(crop_obj["id"])
        pv_class = f"{pv_prefix}___healthy" if pv_prefix and f"{pv_prefix}___healthy" in CLASSES else "Tomato___healthy"
    else:
        health_status = "Diseased"
        disease_name = f"{cname} — {sym_label}"
        lesion_pct = counts.get("lesionAreaPercent", 10.0)
        if health_conf >= 0.85 or lesion_pct >= 25.0:
            severity = "High"
        elif health_conf >= 0.65 or lesion_pct >= 10.0:
            severity = "Moderate"
        else:
            severity = "Low"

        symptoms = f"{sym_obs} Measured surface discoloration/lesion area on specimen: ~{lesion_pct:.1f}%."
        causes = f"{crop_obj['typicalCauses']}. Primary observed pattern: {sym_cause}"
        preventive = [
            f"Isolate or prune heavily affected {cname.lower()} parts and remove decaying debris from the field.",
            "Improve airflow and spacing; avoid overhead watering in late afternoon.",
            "Rotate crops and disinfect pruning tools between plants.",
        ]
        treatments = [
            f"Inspect field symptoms to confirm pathogen before spraying ({', '.join(crop_obj['recommendedTreatments'])}).",
            "Use only CIBRC/locally registered formulations matching the product label dose.",
        ]

        # Map cleanly to closest PV class for legacy downstream compatibility
        pv_prefix = _CROP_ID_TO_PV.get(crop_obj["id"])
        pv_class = "Tomato___Early_blight"
        if pv_prefix:
            candidates = [c for c in CLASSES if c.startswith(f"{pv_prefix}___") and "healthy" not in c.lower()]
            if candidates:
                pv_class = candidates[0]
                if sym_id == "fungal_rot" and any("late_blight" in c.lower() or "black_rot" in c.lower() for c in candidates):
                    pv_class = next(c for c in candidates if "late_blight" in c.lower() or "black_rot" in c.lower())
                elif sym_id == "rust_pustules" and any("rust" in c.lower() for c in candidates):
                    pv_class = next(c for c in candidates if "rust" in c.lower())
                elif sym_id == "powdery_mildew" and any("powdery" in c.lower() for c in candidates):
                    pv_class = next(c for c in candidates if "powdery" in c.lower())

    # Compatibility top3 list
    compat_top3 = [
        {"class": pv_class, "formattedName": disease_name, "confidence": float(health_conf if not uncertain else crop_conf)}
    ]
    for item in top3_crops[1:3]:
        compat_top3.append({
            "class": item["id"],
            "formattedName": f"{item['name']} ({item['percent']} crop match)",
            "confidence": float(item["prob"]),
        })

    return {
        "status": "success",
        "uncertain": uncertain,
        "plantConfidence": round(is_plant_prob, 4),
        "crop": {
            "id": crop_obj["id"],
            "name": crop_obj["name"],
            "scientificName": crop_obj["scientificName"],
            "category": crop_obj["category"],
            "confidence": float(crop_conf),
            "supportedCategories": len(CROPS_63),
        },
        "top3Crops": top3_crops,
        "healthStatus": health_status,
        "healthConfidence": float(health_conf),
        "diseaseAnalysis": {
            "diseaseName": disease_name,
            "symptomCategory": sym_id if not uncertain and is_diseased else ("none" if not uncertain else "uncertain"),
            "symptoms": symptoms,
            "severity": severity,
            "causes": causes,
        },
        "counts": counts,
        "recommendations": {
            "preventiveMeasures": preventive,
            "treatmentSuggestions": treatments,
            "candidates": [] if (uncertain or not is_diseased) else list(crop_obj["recommendedTreatments"]),
        },
        # Backward compatibility fields for Model 2 & existing tests
        "predictedClass": pv_class,
        "confidence": float(crop_conf if uncertain else health_conf),
        "top3": compat_top3,
        "pdddTop": pddd_top,
    }


def predict(image_source, model=None, top_k: int = 3) -> List[Dict[str, Any]]:
    """Backward-compatible wrapper returning ranked top-k predictions."""
    analysis = analyze_crop(image_source, model=model)
    return analysis["top3"][:top_k]


def run_worker():
    """Persistent JSON-RPC loop over stdin/stdout for zero-latency 63-crop server calls."""
    import sys
    import base64

    model = load_model()
    _get_clip_bundle(next(model.parameters()).device)

    sys.stdout.write(json.dumps({"status": "ready", "crops_63": len(CROPS_63), "pddd_classes": len(PDDD_CLASS_INDICES)}) + "\n")
    sys.stdout.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            action = req.get("action", "predict")
            if action == "ping":
                res = {"status": "ok"}
            elif action == "predict":
                if "base64" in req:
                    data = req["base64"]
                    if "," in data:
                        data = data.split(",", 1)[1]
                    raw_bytes = base64.b64decode(data)
                    res = analyze_crop(raw_bytes, model=model)
                elif "path" in req:
                    res = analyze_crop(Path(req["path"]), model=model)
                else:
                    raise ValueError("No image data provided (expected 'base64' or 'path')")
            else:
                res = {"status": "error", "message": f"Unknown action: {action}"}
        except Exception as err:
            res = {"status": "error", "message": str(err)}

        sys.stdout.write(json.dumps(res) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        run_worker()
    elif len(sys.argv) > 1:
        img_path = Path(sys.argv[1])
        if img_path.exists():
            print(json.dumps(analyze_crop(img_path), indent=2))
        else:
            print(json.dumps({"error": f"File not found: {img_path}"}))
    else:
        print("Usage: python -m models.plant_disease_model <image_path> | --worker")
