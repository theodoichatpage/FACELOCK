"""RunPod pilot handler. ComfyUI only listens on the worker loopback."""

import base64
from functools import lru_cache
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from PIL import Image
import runpod

from strict import protect_and_verify, read_image, validate_masks, write_png
from workflow import make_workflow

COMFY = Path("/opt/ComfyUI")
IMAGE_FIELDS = ("original", "protected_mask", "edit_mask")
MAX_INPUT_BASE64 = 6_000_000
TIMEOUT_SECONDS = 600
LOCAL_HTTP = build_opener(ProxyHandler({}))


def local_request(port, route, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(
        f"http://127.0.0.1:{port}{route}", data=data,
        headers={"Content-Type": "application/json"},
    )
    with LOCAL_HTTP.open(request, timeout=10) as response:
        return json.load(response)


def reserve_port():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return server.getsockname()[1]


@lru_cache(maxsize=1)
def verified_checkpoint():
    model = Path(os.environ["FACELOCK_CHECKPOINT"]).resolve(strict=True)
    if model.suffix != ".safetensors" or not model.is_file():
        raise RuntimeError("Checkpoint must be a safetensors file")
    expected = os.environ["FACELOCK_CHECKPOINT_SHA256"].lower()
    if not re.fullmatch("[0-9a-f]{64}", expected):
        raise RuntimeError("Invalid checkpoint digest")
    with model.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != expected:
            raise RuntimeError("Checkpoint digest mismatch")
    return model, expected


def infer(directory, settings, checkpoint):
    port = reserve_port()
    config = directory / "extra_paths.json"
    config.write_text(json.dumps({"facelock": {"checkpoints": str(checkpoint.parent)}}))
    graph = make_workflow(
        "source.png", "edit.png", checkpoint.name, settings["prompt"], settings["seed"],
    )
    command = [
        sys.executable, str(COMFY / "main.py"), "--listen", "127.0.0.1",
        "--port", str(port), "--input-directory", str(directory / "input"),
        "--output-directory", str(directory / "out"), "--temp-directory", str(directory / "temp"),
        "--extra-model-paths-config", str(config),
        "--disable-auto-launch", "--disable-metadata",
    ]
    with (directory / "comfy.log").open("wb") as log:
        process = subprocess.Popen(command, cwd=COMFY, stdout=log, stderr=log)
        try:
            deadline = time.monotonic() + TIMEOUT_SECONDS
            while time.monotonic() < deadline and process.poll() is None:
                try:
                    local_request(port, "/system_stats")
                    break
                except (URLError, TimeoutError):
                    time.sleep(1)
            else:
                raise RuntimeError("ComfyUI did not start")
            try:
                prompt = local_request(port, "/prompt", {"prompt": graph})
            except HTTPError as error:
                raise RuntimeError(f"ComfyUI rejected the workflow (HTTP {error.code})") from error
            prompt_id = prompt["prompt_id"]
            while time.monotonic() < deadline and process.poll() is None:
                entry = local_request(port, f"/history/{prompt_id}").get(prompt_id)
                if entry:
                    if entry["status"]["status_str"] != "success":
                        raise RuntimeError("ComfyUI reported an inference error")
                    image = entry["outputs"]["11"]["images"][0]
                    output_root = directory / "out"
                    output = (output_root / image["subfolder"] / image["filename"]).resolve()
                    if not output.is_relative_to(output_root):
                        raise RuntimeError("Output escaped the job directory")
                    return output.read_bytes()
                time.sleep(1)
            raise RuntimeError("ComfyUI inference timed out or stopped")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def _process(job):
    inputs = job.get("input")
    if not isinstance(inputs, dict):
        raise ValueError("input must be an object")
    encodings = [inputs.get(key) for key in IMAGE_FIELDS]
    if not all(isinstance(value, str) and value for value in encodings):
        raise ValueError("Provide original, protected_mask and edit_mask as base64 strings")
    if sum(map(len, encodings)) > MAX_INPUT_BASE64:
        raise ValueError("Combined base64 images exceed the pilot limit")
    prompt, seed, case = inputs.get("prompt"), inputs.get("seed"), inputs.get("case")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 600:
        raise ValueError("Provide a portrait edit prompt of 1–600 characters")
    if type(seed) is not int or not 0 <= seed < 2**53:
        raise ValueError("seed must be a nonnegative safe integer")
    if case not in ("clothes", "body_pose", "background"):
        raise ValueError("Unknown pilot case")
    decoded = [base64.b64decode(value, validate=True) for value in encodings]
    original = read_image(decoded[0])
    protected, edit = [read_image(data, mask=True) for data in decoded[1:]]
    validate_masks(original, protected, edit)

    checkpoint, digest = verified_checkpoint()
    start = time.monotonic()
    with TemporaryDirectory(prefix="facelock-") as temp:
        directory = Path(temp)
        input_dir = directory / "input"
        input_dir.mkdir()
        (input_dir / "source.png").write_bytes(write_png(original))
        (input_dir / "edit.png").write_bytes(write_png(edit.convert("RGB")))
        output = infer(directory, inputs, checkpoint)
        with Image.open(BytesIO(output), formats=("PNG",)) as stitched:
            data, report = protect_and_verify(original, stitched, protected, edit)
    return {
        "image_png_base64": base64.b64encode(data).decode("ascii"),
        "sha256": hashlib.sha256(data).hexdigest(),
        "checkpoint_sha256": digest,
        "case": case,
        "seed": seed,
        "worker_seconds": round(time.monotonic() - start, 2),
        "pixel_qa": report,
        "review_status": "needs_review",
    }


def handler(job):
    try:
        return _process(job)
    except ValueError as error:
        return {"error": str(error)}
    except (RuntimeError, KeyError, OSError) as error:
        print(f"Pilot failed: {type(error).__name__}", file=sys.stderr)
        return {"error": "Pilot worker could not complete processing"}


if __name__ == "__main__":
    runpod.serverless.start({"handler": handler})
