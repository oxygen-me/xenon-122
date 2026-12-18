# xenon-122

**a local-first media utility toolbox.**

xenon-122 is an open-source, windows-only desktop application written in python.

it brings together media downloading, conversion, analysis, and file manipulation in one place. it includes both a graphical interface and a command-line interface, which share the same underlying engine.



### features

* **downloader** — retrieve media from supported online sources using yt-dlp.
* **torrent support**— handle user-provided torrent files through libtorrent.
* **converter** — convert between common audio, video, and image formats.
* **analyzer** — inspect media properties, codecs, streams, metadata, and technical info.
* **image tools**— resize, crop, compress, and convert images.
* **audio tools**— inspect, convert, extract, and manipulate audio.
* **video tools** — inspect, convert, trim, merge, and extract media.
* **media viewer**— preview images and play audio and video directly within the application.

additional lightweight editing functionality is planned.



### interfaces

xenon-122 provides two interfaces:

- **desktop gui** — a modern dark-theme interface built with pyside6
- **cli** — a command line interface with colored output, progress indicators, and batch operations

both interfaces use the same python backend.



### technology

| component            | technology  |
| -------------------- | ----------- |
| language             | python 3.13 |
| gui                  | pyside6     |
| media processing     | ffmpeg      |
| media inspection     | ffprobe     |
| media downloading    | yt-dlp      |
| torrent engine       | libtorrent  |
| image processing     | pillow      |
| audio metadata       | mutagen     |
| cli formatting       | rich        |
| executable packaging | pyinstaller |



### requirements

- windows 10 or newer
- 64-bit python 3.13
- ffmpeg and ffprobe
- compatible libtorrent distribution

additional dependencies are managed through the project's requirements files.



### installation

installation instructions will be added once the initial development build is available.



### development

xenon-122 is developed in python with a modular architecture.

the graphical interface and command-line interface are kept separate from the underlying processing logic. this allows functionality to be shared without duplicating implementation.



### licensing

xenon-122 is distributed under the gnu general public license v3.0.

third-party dependencies and bundled executables retain their respective licenses and redistribution requirements. see `LICENSE.md` and `third-party-notices.md` for additional information.



### project status

**currently in initial development.**

everything, yes, *everything* is subject to change.