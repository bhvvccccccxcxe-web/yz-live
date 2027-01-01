# yz-live

Encoder for the continuous study live stream on the يلا نذاكر channel.

`gen.py` renders one 1280x720 frame per second (countdown, mode label, round, clock)
on top of `backdrop.png`, piped into ffmpeg which pushes to YouTube RTMP.
The workflow runs on a schedule so one job hands over to the next.

The stream key lives in the repository secret `YT_KEY` and is never in this repo.

## A new broadcast: chat off from the start

A broadcast that is already live cannot have its live chat closed: YouTube drops
the "المحادثة المباشرة" setting from the edit page once the stream starts, and the
chat panel in the control room is a cross-origin YouTube frame with no reachable
control. So the setting has to be made when the broadcast is created.

When you create a broadcast for this channel (Studio > إنشاء > بث مباشر), before
saving:

- open **عرض المزيد من الخيارات**
- under **المحادثة المباشرة**, choose **تعطيل المحادثة المباشرة**

The channel's night rule: chat stays closed until 5:00 Cairo. Re-enable it only
when someone asks for chat, not on a schedule the encoder runs.

The encoder itself never touches broadcast settings. Changing them mid-stream
(privacy, chat, DVR) is a manual, human decision.
