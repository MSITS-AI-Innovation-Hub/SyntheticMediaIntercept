# Audio codec retraining protocol (written 2026-11-25, before the run)

Problem: the ASVspoof-trained audio head flags most real speech once it is MP3-encoded
(codec check, `docs/week5-status.md` section 11: 0/30 real clips flagged as WAV or AAC,
20/30 as 128k MP3, 18/30 as 64k MP3). ASVspoof 2019 LA audio is uncompressed FLAC, so the
head never saw codec artifacts on real speech.

Change: refit the same head (frozen wav2vec2 XLS-R 300M at the pinned revision, layer 6,
mean+std pooling over 4 s clips, logistic regression) on ASVspoof 2019 LA audio **plus an
MP3-encoded copy of every train and dev utterance**. Nothing else changes.

## Rules (fixed before the run)
1. Data: ASVspoof 2019 LA from Edinburgh DataShare (`LA.zip`, MD5 30c98f11d8b2bc21f2c257bfd78bb5c5,
   Open Data Commons Attribution License), downloaded and processed on an AWS instance only.
2. MP3 copies: ffmpeg/libmp3lame, bitrate chosen per utterance from 32k, 64k, 96k, 128k and
   192k by a hash of the utterance ID (deterministic), decoded back to 16 kHz mono.
3. Training uses LA train (clean + MP3). Regularisation is chosen by EER on LA dev
   (clean + MP3) only. The layer stays 6, as in the current head.
4. LA eval (attacks A07-A19, none in training) is scored **once** with the frozen choice,
   clean and as MP3 (64k or 128k per utterance by hash), and every result is reported.
5. The codec check clips (30 real LibriSpeech, 12 macOS TTS) revealed the problem; they are
   used only to re-run the same check after the fit, never for any choice.
6. The fixed 0.5 threshold is kept. The MP3 "unreliable" rule in `backend/audio_trained.py`
   is removed only if the new head's MP3 false-positive rate on LA eval bona fide speech and in
   the codec check is comparable to its clean rate; otherwise it stays, and that is reported.
7. The old head, its results and this protocol stay in the record whatever the outcome.
