# ComfyUI workflow setup

1. Start ComfyUI locally and build/test the workflow in its UI.
2. Use **Save (API Format)**, not the ordinary workflow save.
3. Save the exported JSON as `workflows/comfyui_api_workflow.json`. This file is git-ignored by default because it may contain machine-specific details.
4. Find the node ID for the text prompt node. Its inputs must contain `text` or `prompt`.
5. Set `COMFYUI_PROMPT_NODE_ID` in `.env.local`.
6. If your workflow supports image-to-image or inpainting, set `COMFYUI_IMAGE_NODE_ID` to an image-loader node with an `image` input. The API will upload the user's reference image and replace that input.
7. Restart the API and check `/api/status`.

The backend submits the workflow to ComfyUI's local HTTP API, polls its history, and returns the first generated image. Workflow node names vary, so the project does not invent a universal workflow or silently rewrite arbitrary graph connections. Confirm that the chosen workflow actually uses the prompt and optional image input.

Keep ComfyUI bound to localhost or behind a secured private network. Do not expose its unauthenticated API directly to the internet.
