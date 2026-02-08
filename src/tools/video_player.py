import cv2
import os
import subprocess
from PyQt5.QtCore import QPointF, QTimer

os.environ["OPENCV_FFMPEG_LOGLEVEL"] = "-8"


def check_video_codec(video_path):
    """Verifica el codec del video usando ffprobe."""
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'error', '-select_streams', 'v:0',
             '-show_entries', 'stream=codec_name', '-of', 'csv=p=0', video_path],
            capture_output=True, text=True, timeout=10
        )
        codec = result.stdout.strip().lower()
        return codec if codec else None
    except Exception:
        return None


def get_accurate_frame_count(video_path):
    """Obtiene el conteo de frames preciso usando ffprobe."""
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'error', '-select_streams', 'v:0',
             '-show_entries', 'stream=nb_frames', '-of', 'csv=p=0', video_path],
            capture_output=True, text=True, timeout=10
        )
        nb_frames = result.stdout.strip()
        if nb_frames and nb_frames != 'N/A' and nb_frames.isdigit():
            return int(nb_frames)

        result = subprocess.run(
            ['ffprobe', '-v', 'error', '-select_streams', 'v:0',
             '-count_packets', '-show_entries', 'stream=nb_read_packets',
             '-of', 'csv=p=0', video_path],
            capture_output=True, text=True, timeout=120
        )
        nb_packets = result.stdout.strip()
        if nb_packets and nb_packets.isdigit():
            return int(nb_packets)

        return -1
    except Exception:
        return -1


def transcode_video_to_h264(input_path):
    """Recodifica un video a H.264 para mejor compatibilidad con OpenCV."""
    video_dir = os.path.dirname(input_path)
    video_name = os.path.splitext(os.path.basename(input_path))[0]
    output_path = os.path.join(video_dir, f"{video_name}_h264.mp4")

    if os.path.exists(output_path):
        return output_path

    try:
        cmd = [
            'ffmpeg', '-y', '-i', input_path,
            '-c:v', 'libx264', '-preset', 'fast', '-crf', '18',
            '-c:a', 'copy', '-movflags', '+faststart', output_path
        ]
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        process.communicate()

        if process.returncode == 0 and os.path.exists(output_path):
            cap_test = cv2.VideoCapture(output_path)
            if cap_test.isOpened():
                ret, _ = cap_test.read()
                cap_test.release()
                if ret:
                    return output_path
            os.remove(output_path)

        return input_path
    except Exception:
        return input_path


class CountingLine:
    """Línea de conteo."""
    def __init__(self, id, access, name, start: QPointF, end: QPointF):
        self.id = id
        self.access = access
        self.name = name
        self.start = start
        self.end = end
        self.selected = False


class VideoPlayer:
    """Reproductor de video."""

    def __init__(self, video_path, callback, auto_transcode=True):
        self.original_video_path = video_path
        self.video_path = video_path

        if auto_transcode and video_path:
            codec = check_video_codec(video_path)
            if codec in ['hevc', 'h265', 'hev1']:
                test_cap = cv2.VideoCapture(video_path, cv2.CAP_FFMPEG)
                needs_transcode = False

                if test_cap.isOpened():
                    error_count = 0
                    for i in range(30):
                        ret, _ = test_cap.read()
                        if not ret:
                            error_count += 1
                    test_cap.release()
                    if error_count > 5:
                        needs_transcode = True
                else:
                    needs_transcode = True

                if needs_transcode:
                    transcoded_path = transcode_video_to_h264(video_path)
                    if transcoded_path != video_path:
                        self.video_path = transcoded_path

        self.cap = cv2.VideoCapture(self.video_path, cv2.CAP_FFMPEG)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 3)
        self.original_size = (
            int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        )

        opencv_frame_count = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        accurate_frame_count = get_accurate_frame_count(self.video_path)
        self.total_frames = accurate_frame_count if accurate_frame_count > 0 else opencv_frame_count

        self.timer = QTimer()
        self.timer.timeout.connect(self._update_frame)
        self.frame_number = 0
        self.display_rate = 3
        self.video_playing = False
        self.display_callback = callback
        self._is_released = False

    def is_valid(self):
        if self._is_released or self.cap is None:
            return False
        try:
            return self.cap.isOpened()
        except Exception:
            return False

    def release(self):
        try:
            self._is_released = True
            self.pause()
            if self.timer:
                self.timer.stop()
            if self.cap:
                self.cap.release()
                self.cap = None
        except Exception:
            pass

    def _update_frame(self):
        if not self.video_playing or not self.is_valid():
            return

        if self.frame_number >= self.total_frames - 1:
            self.pause()
            return

        frame = None
        for _ in range(self.display_rate):
            ret, temp_frame = self.cap.read()
            if ret and temp_frame is not None:
                frame = temp_frame

        if frame is not None:
            self.frame_number = int(self.cap.get(cv2.CAP_PROP_POS_FRAMES))
            self.display_callback(frame)

    def draw_frame(self, frame_number):
        if not self.is_valid():
            return None

        frame_number = max(0, min(frame_number, self.total_frames - 1))

        try:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_number)
            ret, frame = self.cap.read()
            if ret and frame is not None:
                self.display_callback(frame)
                return frame
        except Exception:
            pass

        return None

    def play(self):
        self.video_playing = True
        self.timer.start(1)

    def pause(self):
        self.video_playing = False
        self.timer.stop()
