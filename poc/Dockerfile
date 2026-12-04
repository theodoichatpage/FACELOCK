FROM pytorch/pytorch:2.8.0-cuda12.8-cudnn9-runtime

ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY poc/upstream.lock poc/requirements.txt /app/
RUN set -eux; . ./upstream.lock; \
    git init /opt/ComfyUI; \
    git -C /opt/ComfyUI fetch --depth=1 https://github.com/Comfy-Org/ComfyUI.git "$COMFYUI_COMMIT"; \
    git -C /opt/ComfyUI checkout --detach FETCH_HEAD; \
    crop_dir=/opt/ComfyUI/custom_nodes/ComfyUI-Inpaint-CropAndStitch; \
    git init "$crop_dir"; \
    git -C "$crop_dir" fetch --depth=1 https://github.com/lquesada/ComfyUI-Inpaint-CropAndStitch.git "$CROP_AND_STITCH_COMMIT"; \
    git -C "$crop_dir" checkout --detach FETCH_HEAD; \
    pip install --no-cache-dir -r /opt/ComfyUI/requirements.txt -r /app/requirements.txt; \
    pip check

COPY poc/strict.py poc/workflow.py poc/worker.py /app/
CMD ["python", "/app/worker.py"]
