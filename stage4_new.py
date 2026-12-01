        # Stage 4: Generate video with flashtalk (talking head with natural movement)
        set_job(jid, {"status": "running", "stage": "generating_video", "progress": 40})
        print(f"[{jid}] Starting flashtalk...")
        result = fal_client.subscribe(
            "fal-ai/flashtalk",
            arguments={"image_url": portrait_url, "audio_url": audio_url, "enhance_quality": True, "sync_mode": "high"}
        )
        print(f"[{jid}] Flashtalk done: duration={result.get('duration')}s")
        output_url = result.get("video", {}).get("url")
        if not output_url:
            raise Exception("No video URL from flashtalk: " + str(result))

        # Stage 5: Download
        set_job(jid, {"status": "running", "stage": "downloading", "progress": 80})
        raw_path = str(OUTPUT_DIR / f"{jid}_raw.mp4")
        import urllib.request as _ur2
        _ur2.urlretrieve(output_url, raw_path)
        print(f"[{jid}] Downloaded raw video.")
