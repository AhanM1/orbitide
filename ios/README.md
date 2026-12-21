# iOS client (starts in Stage 2)

Nothing is built here yet. The client will own:

- **SwiftUI remote:** Identify, Calibrate and Play buttons that send HTTP/JSON commands to the Mac host.
- **Calibration mic:** `AVAudioSession` in `.measurement` mode, so voice processing and AGC don't distort the measurement. Recording starts *before* the test sequence is requested and stops after it finishes. The WAV and its sample rate are uploaded with the session ID.
- **AR (Stage 4):** ARKit tracking, plus the seat, facing direction and usable surfaces the user marks. Each surface gets a stable ID that is sent to the host. RealityKit shows the footprint and orientation arrow. The phone owns the AR session and maps host-returned IDs back to local anchors.
- **RoomPlan (Stage 5):** optional on LiDAR devices. Manual surface selection always stays available.

Needed before Stage 2: the iPhone model, iOS version and whether it has LiDAR.
