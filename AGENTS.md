# Tele Helper contributor guide

## Working boundaries

- `server/` is copied into `~/tele/` on the Pi. `client/` contains the helper web app and its Sites signaling API. `docs/` is public GitHub Pages content, built directly from main. Do not import private deployment files into either public surface.
- Preserve the device’s existing `.env`, state database, authentication files, models and unrelated services. Use a known SSH host key. Read only the configuration names needed for diagnosis. Never log a password, bearer token, SDP, live transcript or private image.
- Keep the touch flow usable at 720×1280 with no keyboard. Keep Back, Home and the KST date on every page. Require a fresh parent action to share, and end sharing when the user leaves. Never implement phone input injection.
- Keep the UI thread free of inference, HTTP, WebRTC and recording waits. Drop results for old sessions. Gate network actions by mode, avoid replaying ambiguous paid requests and never send mock booking content.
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
- Keep the web checkbox, source QR controls, displayed charts and summary data consistent. Use `python3 -m checks.tour <output-folder>` from the server folder for synthetic Pages screenshots. Review them before publication. Never include issued credentials in screenshots.
- Deep thinking is opt-in for the current AI session. Keep web search independent, count explicit failed-step taps only and never replay a question when suggesting a switch. Leave history summaries on the default model.

Check relative links and browser rendering for the introduction page, including the offline image fallback and 3D controls. Verify public URLs and the actual deployed revision before reporting publication.
