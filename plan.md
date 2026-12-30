# Airport non-aero analytics: Mac demo plan

**Goal:** by Monday 21 Dec, a 10-minute demo of footfall, heatmap, dwell, queue alerts and number plates (ANPR) that is built and shown on this Mac. No NVIDIA GPU, server or internet needed on the call.

## 1. What changed
- The demo runs fully on the Mac's CPU. DeepStream, TensorRT, CUDA, Jetson and Docker are removed from the build.
- We process the videos before the call, then play the finished result. Nothing heavy runs during the call.
- Real airport stock footage replaces the simulated food-court video.

## 2. This Mac, measured
- Intel i9-9980HK, 8 cores, 32 GB RAM.
- YOLO26m + Ultralytics Tracker on CPU at 1280 px: 0.82 frames/s in a 20-frame test, about 31 people found per frame.
- Recorded clips are processed in full before the call.
- A live RTSP camera works too, but the Mac only checks about 1 to 2 pictures a second, using a smaller picture, so fast walkers can be missed.
- The Mac's AMD graphics chip failed with our current PyTorch setup, so we don't rely on it.
- Both clips have about 950 frames: roughly 20 minutes of processing, done once.

## 3. Videos (Pexels, free for business use)
- `airport_concourse.mp4`, 10.6 s: footfall, heatmap, passing traffic, time near the shop.
- `airport_security_queue.mp4`, 27.9 s: queue count and alert.
- `bengaluru_road_anpr.mp4`, 10.7 s: Indian plates on a city road, for ANPR.

## 4. Architecture
```
Video file path or RTSP address (typed on the Cameras page)
      |
      v
videos.py: copies a file and runs track.py on it
live.py: watches an RTSP camera, finds people in the newest picture, keeps the last 5 minutes
      |
      v
track.py: YOLO26M finds people, Ultralytics Tracker gives temporary IDs
      |
      v
output/<video>_tracks.json  +  config.json (lines, areas, limits)
      |
anpr.py: finds plates and reads them (fast-alpr, ONNX, CPU), joins readings per vehicle
      |
      v
measures.py: footfall | heatmap | dwell | queue alert | plates per zone
      |
      v
server.py (FastAPI, this Mac only)  -->  one page per feature
      |
      v
reports.py: one feature, one camera, one day  -->  PDF or CSV (fpdf2)
```

## 5. Tech stack
- **Language:** Python 3.11
- **Detection and tracking:** Ultralytics 8.4.244 (YOLO26m, Ultralytics Tracker), PyTorch 2.2.2 on CPU
- **Video and geometry:** OpenCV 4.9, FFmpeg, NumPy, Shapely
- **Number plates:** fast-alpr 0.4.0 with open-image-models (plate finder) and fast-plate-ocr (plate reader), ONNX Runtime 1.23.2 on CPU, models in `demo/models/anpr`
- **Dashboard:** FastAPI server on this Mac; plain HTML, CSS and JavaScript pages; no internet needed
- **Tests:** pytest
- Installed in its own environment, `demo/.venv`, so LogicEye isn't affected.

## 6. Workflow, with the tech at each step
1. **Set up the view:** add a camera by video file path or live RTSP address. On each page, add as many zones as needed (up to 20), give each one a name, and draw its line or area.
2. **Steady the picture:** correct small camera shifts so lines stay in place (OpenCV).
3. **Find and follow people:** YOLO26m, then Ultralytics Tracker, which also compares clothing and appearance. No face recognition.
4. **Footfall:** count people crossing a line, in and out.
5. **Heatmap:** add up where people stand and walk, then lay it over the view.
6. **Dwell:** time spent in the shop zone. The clip is short, so this shows the method only.
7. **Queue alert:** smooth the count, then alert when it stays above a limit. Use a short trigger, about 5 s, labelled "demo setting". The proposed live rule is 6 people for 30 s.
8. **Number plates:** find each plate, read it a few times as the car drives past, keep the best reading. Log the zone, time in, time out, and flag watchlist plates or long stays.
9. **Show:** start `server.py`, open http://localhost:8100, sign in, and share the screen. The Dashboard opens first.
   - The very first visit asks you to create a name, email and password. After that the same page asks for the email and password.
   - The sign-in page has a silver background with the form on the left and a dark card on the right showing the aircraft photo through a cabin window. It lists no features and no numbers.
   - The Google, Apple and Microsoft buttons under the form are for show only. Clicking one says so and points back to email and password. Do not click them on the call.
   - You stay signed in for 12 hours, or until the server stops. Five wrong passwords lock sign-in for one minute.
   - Each Dashboard chart has a Customise button: shape (line, filled line, columns, bars, doughnut, pie, heat grid), colours, numbers on the chart, 3D depth, or a table. The browser remembers the choices.
   - The button in the top right corner fills the whole screen, and stays full while you move between pages. Press Esc to leave. Use it during the call.
10. **Reports:** pick a camera, analytic, zone (or all zones) and day, then download PDF or CSV.
   - Every report has several graphs: through the day, by hour, by zone, and how long people stayed. Each has the same Customise button as the Dashboard.
   - A "Chart type" row of tiles sits above the report: Best fit, Line, Filled line, Columns, Bars, Doughnut, Pie, Heat grid, Table. One click redraws every graph that can take that shape. "Best fit" gives each graph the shape that suits it.
   - New graphs: a doughnut for in and out and for time over the queue limit, a heat grid of the busiest parts of the view, and a scatter of each visit or vehicle (when it began, how long it lasted).
   - The PDF draws the same graphs as plain bars and dots. The shape tiles change the screen only.
   - "All cameras" gives one report over every camera, with the cameras compared side by side first. "All analytics" gives every analytic in one report. Both can be chosen together.
   - A recorded video is reported on the day it was added, so in a combined report each camera shows its own day.
   - All cameras with all analytics is long: about 9 seconds to open, and a PDF of about 40 pages. For the call, prefer all cameras with one analytic.
11. **Cameras:** each camera has a Rename button. The new name shows everywhere, and saved numbers and zones are kept. Two cameras cannot share a name.
12. **Airport zones (North, South, East, West):** every camera can belong to one, chosen in the Add camera form (video file and RTSP alike) or later in the Zone box on its card. Buttons for All zones, North, South, East and West, each with its number of cameras, sit in the Dashboard banner and above the Cameras list. Clicking one shows only that zone's cameras, and on the Dashboard the tiles, charts and alerts count only those. The browser remembers the choice. Camera lists on the analytics and Reports pages are grouped by zone. These are parts of the airport, not the lines and areas drawn on a camera's picture.
13. **Autoplay:** opening any analytics page (Footfall, Heatmap, Dwell time, Queue alert, ANPR) starts the chosen camera's video by itself, muted and looping, with the numbers and lines moving along. Picking another camera starts that one. Opening Settings to draw pauses it; Cancel or Save starts it again. On the Heatmap page the video plays under the heat colours. If a browser ever blocks it, the first click or key press on the page starts it.
   - Keep Low Power Mode off for the call (System Settings › Battery). With it on, Safari won't start any video until you click, and the Mac runs slower too.

## 7. Files in `Desktop/Airpot/demo`
```
server.py      starts the dashboard at http://localhost:8100
auth.py        sign-in: who may sign in, and who is signed in now
users.json     made on first sign-in. Holds a scrambled password, never the password itself
videos.py      the list of videos, and preparing new ones
track.py       finds and follows people
measures.py    the four people measures
anpr.py        reads number plates and joins them per vehicle
read_plates.py reads the plates of a recorded video
results.py     the numbers for each zone, used by the pages and the Dashboard
live.py        watches RTSP cameras
history.py     saves what live cameras see, one file per day, for reports
reports.py     builds the reports and the PDF and CSV files
config.json    settings for each video, changed from the dashboard
web/           the pages: Sign in, Dashboard, Footfall, Heatmap, Dwell time, Queue alert, ANPR, Reports, Cameras
               (charts.js draws every chart, style.css holds the look, flight.jpg is the photo
                in the sign-in page's window and the Dashboard banner, logo-light.png is the logo with
                white letters for the dark side bar, fonts/ holds the two fonts so no internet is needed)
tests/         checks for the measures, cameras and reports
old_version/   backup page that opens without a server
```
- A one-page call brief goes in `docs/call-brief.md`.

## 8. Build order
1. Write the four measures and their tests.
2. Process both clips, then hand-count people in sample frames to compare.
3. Build the page. Figures from the clips are real; any hourly chart is labelled "sample data".
4. Write the call brief: answers, 30-minute run sheet, questions to ask.
5. Rehearse with Wi-Fi off and the charger plugged in.

## 9. What to say on the call
- **Footage:** "This is stock airport footage, processed by our software." Not a customer site, and not live.
- **Flight banks:** offer counts by hour and zone. Flight times can come later if they share schedule data.
- **StoreSense/POS:** offer a data export for them to combine. Don't promise conversion figures.
- **Number plates:** show the ANPR page if they ask about drop-off lanes or car parks. Say plates are read by AI and can have a wrong letter. Nothing leaves the Mac.
- **Cameras/VMS:** we take standard RTSP streams. Ask which VMS they use.
- **On-premise:** yes, on a small GPU box inside their network. We'd need to buy or borrow it for a pilot.
- **Accuracy:** quote no percentage. Say "line crossings", not "unique passengers".

## 10. After the call (not in this build)
- **Pilot suggestion:** 3-4 cameras in one F&B or retail zone, 1 week of setup, then 4 weeks of data.
- **Hardware:** this Mac isn't suitable for several live cameras. LogicEye's existing setup uses an NVIDIA Jetson Orin NX 16GB.
- **Extra work:** add heatmap, dwell report and queue alerts to LogicEye, which doesn't have them today.

## 11. Risks
- People overlap in the queue clip, so its count is approximate.
- Neither clip shows a food court. Say the same method applies to an F&B queue.
- The Ultralytics software is AGPL-3.0, so confirm our commercial licence before a paid rollout.

## 12. Please confirm
- Is a pre-processed demo, not live detection, fine for Monday? I recommend it.
- Is someone able to provide a GPU box if the airport agrees to a pilot?

**Processing time:** about 20 minutes on this Mac for both clips. Your review and rehearsal are extra.
