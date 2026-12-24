# yz-live

Encoder for the continuous study live stream on the يلا نذاكر channel.

`gen.py` renders one 1280x720 frame per second (countdown, mode label, round, clock)
on top of `backdrop.png`, piped into ffmpeg which pushes to YouTube RTMP.
The workflow runs on a schedule so one job hands over to the next.

The stream key lives in the repository secret `YT_KEY` and is never in this repo.
