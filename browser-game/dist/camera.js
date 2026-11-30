const asset = (name) => new URL('./vendor/mediapipe/' + name, import.meta.url).href;

async function createTracker() {
  const { FilesetResolver, HandLandmarker } = await import('./vendor/mediapipe/vision_bundle.mjs');
  const files = await FilesetResolver.forVisionTasks(asset('wasm'));
  return HandLandmarker.createFromOptions(files, {
    baseOptions: { modelAssetPath: asset('hand-tracking.task') },
    runningMode: 'VIDEO',
    numHands: 1,
    minHandDetectionConfidence: 0.6,
    minHandPresenceConfidence: 0.6,
    minTrackingConfidence: 0.6
  });
}

function cameraMessage(error) {
  switch (error.name) {
    case 'NotAllowedError':
    case 'SecurityError':
      return 'Camera access is blocked. Allow the camera in your browser or play with touch or mouse.';
    case 'NotFoundError':
      return 'No camera found. Connect a camera or play with touch or mouse.';
    case 'NotReadableError':
    case 'AbortError':
      return 'The camera is unavailable. Close other apps using it or play with touch or mouse.';
    default:
      return 'Hand tracking could not start on this device. Try again or play with touch or mouse.';
  }
}

export class CameraInput {
  constructor(videoElement, onPoint, onError) {
    this.video = videoElement;
    this.onPoint = onPoint;
    this.onError = onError;
    this.generation = 0;
    this.stream = null;
    this.tracker = null;
    this.lastPoint = null;
    this.cameraEnded = () => this.fail('Camera disconnected. Reconnect it or play with touch or mouse.');
  }

  async start() {
    this.stop();
    const generation = this.generation;
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('Open the game over HTTPS or localhost to use the camera, or play with touch or mouse.');
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: 'user', width: { ideal: 960 }, height: { ideal: 540 } }
      });
      if (generation !== this.generation) {
        stream.getTracks().forEach(track => track.stop());
        return false;
      }
      this.stream = stream;
      stream.getVideoTracks()[0].addEventListener('ended', this.cameraEnded);
      this.video.muted = true;
      this.video.playsInline = true;
      this.video.srcObject = stream;
      await this.video.play();
      if (generation !== this.generation) return false;
      const tracker = await createTracker();
      if (generation !== this.generation) {
        tracker.close();
        return false;
      }
      this.tracker = tracker;
      this.lastFrame = -1;
      this.lastInference = -Infinity;
      return true;
    } catch (error) {
      if (generation !== this.generation) return false;
      this.stop();
      throw new Error(cameraMessage(error), { cause: error });
    }
  }

  update(timeMs) {
    const video = this.video;
    if (!this.tracker || video.readyState < 2 || video.currentTime === this.lastFrame ||
        timeMs - this.lastInference < 1000 / 30) return;
    this.lastFrame = video.currentTime;
    this.lastInference = timeMs;
    try {
      const tip = this.tracker.detectForVideo(video, timeMs).landmarks[0]?.[8];
      if (!tip || !video.clientWidth || !video.clientHeight) {
        this.clearPoint();
        return;
      }
      // Map the unmirrored model coordinates through CSS object-fit: cover and scaleX(-1).
      const scale = Math.max(video.clientWidth / video.videoWidth, video.clientHeight / video.videoHeight);
      const x = 0.5 + (0.5 - tip.x) * video.videoWidth * scale / video.clientWidth;
      const y = 0.5 + (tip.y - 0.5) * video.videoHeight * scale / video.clientHeight;
      if (x < 0 || x > 1 || y < 0 || y > 1) {
        this.clearPoint();
        return;
      }
      const previous = this.lastPoint;
      this.lastPoint = previous ? { x: previous.x * 0.35 + x * 0.65, y: previous.y * 0.35 + y * 0.65 } : { x, y };
      this.onPoint(this.lastPoint.x, this.lastPoint.y);
    } catch {
      this.fail('Hand tracking stopped. Try the camera again or play with touch or mouse.');
    }
  }

  clearPoint() {
    if (this.lastPoint) this.onPoint(null);
    this.lastPoint = null;
  }

  fail(message) {
    this.stop();
    this.onError(new Error(message));
  }

  stop() {
    this.generation++;
    if (this.stream) {
      for (const track of this.stream.getTracks()) {
        track.removeEventListener('ended', this.cameraEnded);
        track.stop();
      }
      this.stream = null;
      this.video.pause();
      this.video.srcObject = null;
    }
    if (this.tracker) {
      this.tracker.close();
      this.tracker = null;
    }
    this.clearPoint();
  }
}
