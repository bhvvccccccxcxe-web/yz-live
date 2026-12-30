set -o pipefail
YT_KEY="${KEY:?no stream key}"
# Light encode so viewers on weak connections do not buffer:
# 20 fps, 640x360, ~600 kbps. Override with VSIZE/VFPS/VBIT if needed.
VSIZE="${VSIZE:-640:360}"
VFPS="${VFPS:-20}"
VBIT="${VBIT:-600k}"
VPRE="${VPRE:-960:540}"
VSRC="${VSRC:-1920x1080}"
# The guest's surah sets its own clock: his window and the gap that
# follows are both exactly as long as the file, so the alternation
# stays in phase however long the recording is.
BG="${BG:-loop1080.mp4}"
# The custom break sits at the wall-clock :50 of the hour. While it is on
# screen the clip owns the sound too: the recitation is muted for exactly
# that window and the clip's own track plays at full level.
VCHAIN="[0:v]fps=${VFPS},scale=${VPRE}:flags=fast_bilinear,format=rgba[bg];[1:v]fps=1,scale=${VPRE}[ov];[bg][ov]overlay=0:0:format=auto:shortest=0,scale=${VSIZE},format=yuv420p[v]"
echo "background input: ${BG}"
echo "streaming for ${DUR}s"
for attempt in $(seq 1 40); do
  START=$(date +%s)
  # A cycle file must start where the wall clock says we are, or the
  # picture and the timer disagree. Seek does not work here: ffmpeg
  # rewinds to the seek point on every loop, so the background would
  # become a short tail loop. Rotate the file once instead, then loop
  # it from 0 - every cycle is then exactly 3600s.
  BGIN="$BG"
  PHASE=0
  CAUDIO=""
  [ -f cycle_audio.m4a ] && CAUDIO=cycle_audio.m4a
  if [ "$BG" = "cycle.mp4" ]; then
    PHASE=$(python3 -c "import importlib.util;spec=importlib.util.spec_from_file_location('g','gen.py');g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g);print(g.phase_seconds())")
    echo "cycle phase ${PHASE}s"
    if [ "$PHASE" != "0" ]; then
      if bash scripts/rotate_cycle.sh cycle.mp4 "$PHASE" cycle_phase.mp4; then
        BGIN=cycle_phase.mp4
        # the clip's sound has to be rotated by the same phase or it
        # would sit at a different place in the loop than the picture
        if [ -f cycle_audio.m4a ]; then
          if ffmpeg -v error -y -i cycle_audio.m4a -filter_complex \
            "[0:a]atrim=start=${PHASE}:end=3600,asetpts=PTS-STARTPTS[t];[0:a]atrim=start=0:end=${PHASE},asetpts=PTS-STARTPTS[h];[t][h]concat=n=2:v=0:a=1[a]" \
            -map "[a]" -c:a aac -b:a 128k cycle_phase_audio.m4a; then
            CAUDIO=cycle_phase_audio.m4a
          fi
        fi
      else
        echo "rotation failed, streaming the cycle from its start"
        PHASE=0
      fi
    fi
  fi
  # The rotation takes real time, so the picture does not start on the
  # phase the clock had when we asked for it. Measure the gap and hand
  # it to gen.py: the timer, the break card and the clip's window are
  # all drawn from the picture's own position, never from the clock.
  SHIFT=$(python3 -c "import importlib.util,sys;spec=importlib.util.spec_from_file_location('g','gen.py');g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g);print((int(sys.argv[1])-g.phase_seconds())%3600)" "$PHASE")
  export CYCLE_SHIFT="$SHIFT"
  echo "picture lags the clock by ${SHIFT}s"
  # The clip's sound lives on the cycle's own audio track, so it is cued
  # by the picture's position in the file, never by the clock.
  CAUD=()
  RDIN=()
  ACHAIN="[2:a]volume=0.6,aresample=48000,aformat=channel_layouts=stereo,apad[a]"
  unset CUSTOM_BREAK_AT CUSTOM_BREAK_SECONDS
  if [ -s cycle.custom_frames ] && [ -f "${CAUDIO:-}" ]; then
    read -r CB_OFF CB_LEN < cycle.custom_frames || true
    CB_LEN_S=$(( CB_LEN / 10 ))
    AT=$(( ((30000 + CB_OFF) / 10 - PHASE + 3600) % 3600 ))
    if [ "$AT" -gt 0 ] && [ $(( AT + CB_LEN_S )) -lt "$DUR" ]; then
      CAUD=(-stream_loop -1 -i "$CAUDIO")
      ACHAIN="[2:a]volume=volume='if(between(t,${AT},$((AT+CB_LEN_S))),0,0.6)':eval=frame,aresample=48000,aformat=channel_layouts=stereo,apad[ra];[3:a]volume=1.0,aresample=48000,aformat=channel_layouts=stereo[ca];[ra][ca]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]"
      CB_AT_S="$AT"; CB_LEN_S2="$CB_LEN_S"
      echo "custom break at t=${AT}s for ${CB_LEN_S}s - its own sound, recitation muted"
    else
      echo "custom break not inside this run (t=${AT}s DUR=${DUR}s) - sound untouched"
    fi
  fi
  # The overlay is hidden on ffmpeg's own timeline, not on gen.py's
  # clock: the picture position is what decides when the clip is on
  # screen, so a slow encoder can no longer slide the blanking window
  # off the clip and leave the break card drawn over it.
  OVEN=""
  if [ -n "${CB_AT_S:-}" ] && [ -n "${CB_LEN_S2:-}" ]; then
    OVEN=":enable='not(between(t,${CB_AT_S},$((CB_AT_S + CB_LEN_S2))))'"
    echo "overlay hidden on the picture timeline from t=${CB_AT_S}s to $((CB_AT_S + CB_LEN_S2))s"
  fi
  VCHAIN="[0:v]fps=${VFPS},scale=${VPRE}:flags=fast_bilinear,format=rgba[bg];[1:v]fps=1,scale=${VPRE}[ov];[bg][ov]overlay=0:0:format=auto:shortest=0${OVEN},scale=${VSIZE},format=yuv420p[v]"
  # The voice-only bed has nothing under it, so it plays at full
  # level: the 0.6 that keeps a music bed behind a recitation is
  # wrong when the message is the only thing on air.
  case "${AUDIO:-}" in
    audio/voice-only.mp3|audio/omar.mp3|audio/bed.mp3) ACHAIN="${ACHAIN//volume=0.6/volume=1.0}" ;;
  esac
  # The guest reciter rides as a second looping input. His window is
  # the first 495s of every 990s: the bed drops to silence there and
  # his surah plays at full level, so the switch is a crossfade-free
  # hand-off on the same timeline. Never with a custom break, whose
  # own track already owns input 3.
  MIX=0
  if [ "$MIX" = "1" ] && [ -n "${CB_AT_S:-}" ]; then MIX=0; fi
  case "${AUDIO:-audio/recitation.mp3}" in *recitation*) ;; *) MIX=0 ;; esac
  if [ "$MIX" = "1" ] && [ -f assets/guest-maryam.mp3 ] && [ -n "${MIX_PERIOD:-}" ]; then
    RDIN=(-re -stream_loop -1 -i assets/guest-maryam.mp3)
    ACHAIN="[2:a]volume='if(lt(mod(t,${MIX_PERIOD}),${MIX_A_SECS}),0,0.6)':eval=frame,aresample=48000,aformat=channel_layouts=stereo[bed];[3:a]volume='if(lt(mod(t,${MIX_PERIOD}),${MIX_A_SECS}),0.9,0)':eval=frame,aresample=48000,aformat=channel_layouts=stereo[rd];[bed][rd]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,apad[a]"
    echo "reciter mix on: ${MIX_A_NAME} / ${MIX_B_NAME}, ${MIX_PERIOD}s period"
  fi
  # One-off voice note: plays once at the head of the run at full
  # level, and the whole bed ducks under it for exactly its length.
  VIN=()
  if [ "${VOICE_NOTE:-0}" = "1" ] && [ -f assets/voice-note.mp3 ]; then
    VSEC=$(ffprobe -v error -show_entries format=duration -of csv=p=0 assets/voice-note.mp3)
    VIDX=3
    if [ ${#CAUD[@]} -gt 0 ] || [ ${#RDIN[@]} -gt 0 ]; then VIDX=4; fi
    VIN=(-re -i assets/voice-note.mp3)
    ACHAIN="${ACHAIN%\[a\]}[abase];[abase]volume='if(lt(t,${VSEC}),0,1)':eval=frame[abduck];[${VIDX}:a]volume=1.0,aresample=48000,aformat=channel_layouts=stereo,apad=pad_dur=0.2[vc];[abduck][vc]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]"
    echo "voice note: ${VSEC}s at the head, bed ducked under it (input ${VIDX})"
  fi
  # The name on screen is set here, in the step that actually runs
  # gen.py, so it cannot be lost between steps.
  case "${AUDIO:-}" in
    audio/omar.mp3) export CREDIT_TEXT="تلاوة عمر ربيع" ;;
    audio/voice-only.mp3) export CREDIT_TEXT="" ;;
  esac
  echo "credit on screen: ${CREDIT_TEXT:-none}"
  # rw_timeout: a socket that stops answering must fail the write, not block
  # forever. Without it ffmpeg sits in write() until GitHub kills the job at
  # six hours, the hand-over never fires, and the other streams stay down.
  python3 gen.py $((DUR + 300)) | ffmpeg -hide_banner -loglevel warning -stats \
    -re -stream_loop -1 -i "${BGIN}" \
    -f rawvideo -pix_fmt rgba -s ${VSRC:-1920x1080} -r 1 -i pipe:0 \
    -re -stream_loop -1 -i "${AUDIO:-audio/recitation.mp3}" \
    ${CAUD[@]+"${CAUD[@]}"} \
    ${RDIN[@]+"${RDIN[@]}"} \
    ${VIN[@]+"${VIN[@]}"} \
    -filter_complex "${VCHAIN};${ACHAIN}" \
    -map "[v]" -map "[a]" -r ${VFPS} -c:v libx264 -preset veryfast -profile:v high -level 4.1 -pix_fmt yuv420p -g 30 -keyint_min 30 -sc_threshold 0 -force_key_frames "expr:gte(t,n_forced*3)" \
    -b:v ${VBIT} -maxrate ${VBIT} -bufsize 1200k \
    -c:a aac -b:a 128k -ar 48000 -ac 2 \
    -rw_timeout 30000000 \
    -t "$DUR" -f flv "rtmp://a.rtmp.youtube.com/live2/$KEY" || true
  ELAPSED=$(( $(date +%s) - START ))
  if [ "$ELAPSED" -ge $((DUR - 15)) ]; then
    echo "streamed the full ${DUR}s, done"
    break
  fi
  echo "ffmpeg ended early after ${ELAPSED}s, retrying (attempt ${attempt})"
  sleep 10
done
echo "stream step done at $(date -Is)"
