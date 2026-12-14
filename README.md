# Companion Studio: GitHub Actions worker

This standalone private repository processes one authorized recording per daily run, or on demand. No Render, OpenAI API key, or always-on PC required. The runner downloads audio only from the authorized Google Drive input folder, uses Faster Whisper, and writes timestamped text plus metadata to the existing transcript folder. It does not retrieve recordings or captions from Twitch or YouTube. Keep both folders private and do not upload recordings to GitHub. The existing Kotoba Coach deployment remains untouched.

## 1. Create a private GitHub repository
Visit https://github.com/new, choose `companion-studio`, choose Private and initialize with a README. Upload the contents of this package, preserving `.github/workflows/transcribe.yml` exactly. If using the GitHub web UI, create the workflow through Add file > Create new file with the exact path `.github/workflows/transcribe.yml`, and paste its contents; separately upload `worker.py` and optionally `permission-example.json`. Do not upload `.zip` itself or any credentials. The scheduled workflow must be on the default branch. The workflow is manual-only until you explicitly set `STUDIO_ENABLED=true` as an Actions repository variable.

## 2. Authorize Google Drive
Input folder: https://drive.google.com/drive/folders/1YV3mN_b061xOMLDSwSkK7rZ3kFLQ0JVQ
Output folder: https://drive.google.com/drive/folders/1_ndAH1iA55VlRqpatTCJ00LKBjwMVgqr

Install rclone from https://rclone.org/downloads/ on a computer with a browser, then run `rclone config`. Create a Google Drive remote named `studio` (exactly), using an OAuth user account with access to both folders. The worker selects the folder IDs explicitly. Use the `drive` scope for access to existing uploaded files; this grants broad Drive access, so preferably use a separate Google account dedicated to this project, share only the two project folders with it as Editor, and authorize that account instead of your primary account. The dedicated account may need sufficient Drive storage for files it creates. Do not select a shared drive unless you actually use one. Follow rclone's browser authorization flow. For custom OAuth client IDs, follow https://rclone.org/drive/ and avoid short-lived testing-mode authorization. Do not use a service account for personal My Drive uploads without verifying ownership/storage limitations.

Run `rclone config file` to find the config. Use a config containing only the `studio` remote, not unrelated credentials; keep it unencrypted for this workflow. Confirm both folders are accessible (the following commands only list names):

```
rclone lsf studio: --drive-root-folder-id 1YV3mN_b061xOMLDSwSkK7rZ3kFLQ0JVQ
rclone lsf studio: --drive-root-folder-id 1_ndAH1iA55VlRqpatTCJ00LKBjwMVgqr
```

In the private repository open Settings > Secrets and variables > Actions > Secrets > New repository secret. Name it `RCLONE_CONFIG_TEXT` and paste the complete rclone config file content. Never share the token in chat or commit it to GitHub. If OAuth authorization expires or is revoked, replace the secret with a refreshed config. Keep access to the private repository limited. The runner removes its temporary config after each run; this does not restrict the actual OAuth token scope.

## 3. Queue approved media
Upload an audio/video file to the input folder, using a simple filename e.g. `talk-01.mp3`. Upload a separate text file `talk-01.mp3.json`, based on `permission-example.json`, with the actual permission basis, unique source ID, official source URL, title, and `permission_confirmed` true only if you have authorization to transcribe and use that recording. The worker does not check the truth of this declaration. The input folder is never deleted or moved by the worker. Use distinct filenames in Drive. Audio files are limited to 1 GB and two hours, and supported formats are MP3, WAV, M4A, MP4, MKV, FLAC, OGG, WEBM. If a long or corrupt recording repeatedly fails, remove it from the queue or replace it with a permitted shorter excerpt. Prefer a short test file first, ideally your own recording. English model small.en; other languages need a multilingual model. No speaker diarization.

## 4. Test and enable schedule
Actions > Companion Studio transcription > Run workflow > Run workflow. Inspect the result. Verify the transcript and `studio-status.json` appear in the output folder. The worker does not log transcript text. Once validated, create repository variable `STUDIO_ENABLED` = `true` in Settings > Secrets and variables > Actions > Variables. Runs daily at 03:23 UTC and processes at most one new recording per run. It deduplicates by source ID and SHA-256, with deterministic transcript filenames and metadata for recovery. GitHub may delay scheduled jobs. Setting the variable to `false` skips future scheduled jobs (manual still available). GitHub Actions job time limit is 45 minutes, including dependency installation; lengthy transcription may time out. No cache or uploaded GitHub artifacts. At most 1,395 runner minutes per 31 scheduled runs, excluding manual runs; check your account's allowance and set a budget to avoid unexpected charges. Faster Whisper downloads a model and dependencies each run. Five completed unique transcript files trigger the existing ChatGPT milestone automation; it is separate from the worker. Speech duration is detected speech, not verified creator speaking time.

## Verification and limitations
Python compilation, YAML parsing, permission validation, synthetic transcription formatting and mocked queue/dedup tests were run locally. No real OAuth secret, live GitHub runner, or audio inference was tested. The package is not deployed. Creator permission or an applicable license is still needed for recording ingestion. Public VOD availability is not authorization. For fictional character design, use original paraphrased high-level traits and distinct fictional lore, not private identity or verbatim imitation.
