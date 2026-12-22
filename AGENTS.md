# Tele Helper contributor guide

## Working boundaries

- `server/` is copied into `~/tele/` on the Pi. `client/` contains the helper web app and its Sites signaling API. `docs/` is public GitHub Pages content, built directly from main. Do not import private deployment files into either public surface.
- Preserve the device’s existing `.env`, state database, authentication files, models and unrelated services. Use a known SSH host key. Read only the configuration names needed for diagnosis. Never log a password, bearer token, SDP, live transcript or private image.
- Read the family display name from `TELE_HELPER_NAME` in the device’s private `~/tele/.env`. Keep public screenshots, docs, examples and the sign-in page anonymous. Use 가족 in the public tour even when the variable is set. Never hard-code a personal SSH account.
- Keep the touch flow usable at 720×1280 with no keyboard. Keep Back, Home and the KST date on every page. Require a fresh parent action to share, and end sharing when the user leaves. Never implement phone input injection.
- Keep the UI thread free of inference, HTTP, WebRTC and recording waits. Drop results for old sessions. Gate network actions by mode, avoid replaying ambiguous paid requests and never send mock booking content.
- For each online `assist` question or progress tap, clear the prior mark and use one current `PhoneView`. Send the original-resolution phone crop as `image` and the matching gridded preview crop as `overlay`. Exclude margins, use the captured bounds to map `cell` and keep images out of history. Preserve the warning to cover private details. Prompt for public search terms only.
- Keep the online `assist` Structured Outputs schema in sync with `server/tele/guidance.py` and [the service guide](docs/services.md#ai-지원의-위치-표시). For the first pass, stream `confidence` before `text`. Other replies start with `text`. Validate `mode`, `cell`, `vertex`, `color` and integer `opacity` before rendering. Use a shaded, outlined cell, a translucent circle centered on a grid vertex, or no mark. Keep family call pointers and boxes on the existing WebRTC protocol.
- Start guidance without tools. Suppress drafts below CONFIDENCE_FLOOR and recheck the same frame once on the same model. Never retry a transport failure. For the web pass, hold previews until a completed `web_search_call` with `action.type="search"` has a usable HTTPS URL in `action.sources`. Recheck the final response before speaking, showing a mark or saving the answer. A citation alone is insufficient. If validation fails, show the error and withhold guidance. Offline practice must not imply a search occurred.
- Use GPT‑6 Luna by default with medium effort for phone guidance and low effort for chat, language practice and summaries. Use `none` only for a single device-generated lesson opener on default Luna with web and deep thinking off. Deep thinking opts the current AI session into GPT‑6.2 Sol at high effort. Keep search rules independent of that choice. Count explicit failed-step taps only and never replay a question when suggesting a switch. Keep summaries on the default model.
- Write model instructions in Korean. Test pronouns against recent user turns and corrections. For ambiguous intent, ask one question and leave the phone unmarked. Score the words and the marker separately using [the public screen tests](docs/benchmarks/README.md).
- In Study, stream the target-language phrase and validate its Korean meaning before appending it. In Conversation, launch free talk on difficulty selection with an empty situation. Follow the user’s topic in the selected language until they ask for a review. Render furigana locally in Japanese practice and history. Keep transcripts, model input, speech and saved text free of display markup. Validate the Korean feedback, example phrase and Korean translation separately. Search in either mode only on opt-in.
- Default speech synthesis to local Kitten TTS 2 Mini. Only explicit OpenAI selection may send text for paid speech. Persist each engine’s voice independently. Keep weights and generated audio out of Git. Run `.venv-tts/bin/python -m checks.local_tts --full` on the Pi after changing inference. Distinguish waveform checks, simulated playback and physical listening.
- Keep [the daily usage check](docs/benchmarks/day.md) offline by default. Use only public speech samples, the two pinned screen inputs and a temporary database. Keep billing exports and per-request logs out of the repository. Match project, dates, receipts and quantities before attributing charges to the run.
- Use short comments on essential algorithms, descriptive names and progress bars for long downloads. Avoid decorative emoji, noisy logging and unrelated formatting churn.
- When inputs, outputs, algorithms, dependencies or startup change, update the relevant Korean and English README files, client instructions, hardware, UI, service or verification notes. Review GPL-3.0 compatibility and keep third-party notices.

## Verification

Run from the directory containing `tele/` with the Pi packages and downloaded detector.

```sh
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
```

The suite mocks external calls and shutdown. Keep vision tests explicit about whether real ONNX weights were present. Check the physical display separately through Raspberry Pi Connect. Test normal and large text, both navigation buttons, failed requests and a disconnected call. Separate dummy media testing from real hardware checks.

Use Node 24 in `client/` for `node --test test/*.test.mjs`. Run `npm ci --include=dev --include=optional`, `npx tsc --noEmit` and `npm run build`. Test sign-in, unauthorized requests, claim and answer consumption, direct media, annotations, notes and disconnect. Follow the Sites publishing workflow for the configured Site. Keep credentials out of Git and the browser build. A GitHub push alone does not update Sites or the Pi.

- Keep owner maintenance independent of the camera, microphone and family calls. Require a registered PC signature and a one-use ticket, pin the Pi host key and leave SSH account authentication to the system. Never accept arbitrary TCP destinations.
- Run NetworkManager operations in the Wi-Fi worker. Keep passwords out of logs, history, shell arguments and the tour. Remember a secured network only after connection succeeds. Preserve the previous preference on failure and match both SSID and security at startup. Leave the radio off when disabled.
- When testing a route change, verify the selected ICE path and distinguish a fresh authenticated connection from continuity of the current session. Keep a separate recovery path to the Pi. Restore the original network and routing after the test.
- Test missing or identical images, failed or incomplete searches, missing HTTPS sources and progress updates. Verify the web checkbox in chat and both language modes, along with Korean end-of-conversation feedback, source QR controls, marks and charts in live sessions and history. Check that closing a guidance QR code returns to the same step without another request. Use `python3 -m checks.tour <output-folder>` from the server folder for synthetic Pages screenshots. Review them before publication. Never include issued credentials in screenshots.
- Test all three AI mark modes, shared corners of neighboring cells, invalid combinations and the allowed opacity percentages. Check that `none` leaves no previous mark and that family call coordinates still work independently.

Check relative links and browser rendering for the introduction page, including the offline image fallback and 3D controls. Verify public URLs and the actual deployed revision before reporting publication.
