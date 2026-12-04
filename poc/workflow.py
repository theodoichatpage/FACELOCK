"""ComfyUI API graph combining upstream crop, sampling and stitch nodes."""


def make_workflow(image_name, mask_name, checkpoint, prompt, seed, noise=0.95):
    def node(class_type, **inputs):
        return {"class_type": class_type, "inputs": inputs}

    return {
        "1": node("LoadImage", image=image_name),
        "2": node("LoadImageMask", image=mask_name, channel="red"),
        "3": node(
            "InpaintCropImproved", image=["1", 0], mask=["2", 0],
            downscale_algorithm="bilinear", upscale_algorithm="bicubic",
            preresize=False, preresize_mode="ensure minimum resolution",
            preresize_min_width=1024, preresize_min_height=1024,
            preresize_max_width=16384, preresize_max_height=16384,
            mask_fill_holes=False, mask_expand_pixels=0, mask_invert=False,
            mask_blend_pixels=16, mask_hipass_filter=0.1, extend_for_outpainting=False,
            extend_up_factor=1.0, extend_down_factor=1.0,
            extend_left_factor=1.0, extend_right_factor=1.0,
            context_from_mask_extend_factor=1.6, output_resize_to_target_size=True,
            output_target_width=1024, output_target_height=1024,
            output_padding="32", device_mode="cpu (compatible)",
        ),
        "4": node("CheckpointLoaderSimple", ckpt_name=checkpoint),
        "5": node("CLIPTextEncode", clip=["4", 1], text=prompt),
        "6": node(
            "CLIPTextEncode", clip=["4", 1],
            text="deformed hands, extra fingers, extra limbs, duplicate person, text, watermark",
        ),
        "7": node(
            "VAEEncodeForInpaint", pixels=["3", 1], mask=["3", 2], vae=["4", 2], grow_mask_by=0,
        ),
        "8": node(
            "KSampler", model=["4", 0], positive=["5", 0], negative=["6", 0],
            latent_image=["7", 0], seed=seed, steps=25, cfg=6.0,
            sampler_name="dpmpp_2m", scheduler="karras", denoise=noise,
        ),
        "9": node("VAEDecode", samples=["8", 0], vae=["4", 2]),
        "10": node("InpaintStitchImproved", stitcher=["3", 0], inpainted_image=["9", 0]),
        "11": node("SaveImage", images=["10", 0], filename_prefix="portrait"),
    }
