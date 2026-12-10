# YUMA MORNING

The existing Pages URL serves the latest **reviewed** edition and its cited sources.
Each daily editorial run replaces `edition.json` with a Tokyo-dated script: 3–5
verified stories, individual source dates and HTTPS links, facts / context /
practical impact, and a labeled chart or a relationship diagram per story.
Use original Japanese paraphrases and keep examples separate from reported data.
Never commit personal, customer, or business records to this public repo.

Use `python render.py --today --preview` for local previews with ffmpeg, Japanese
Noto fonts, edge-tts and Pillow. The Pages workflow only publishes a current,
validated script, and refuses to replace the prior video if the rendered cut
is outside 19–21 minutes or narration fails. Pushing a reviewed edition to main
starts rendering; a manual dispatch can retry a transient failure.
