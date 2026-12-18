# xenon-122 design document

### 1. project overview

**xenon-122** is a windows-only desktop media utility built with python. it combines a graphical interface and command-line interface around a shared backend.

the application is intended to provide a central place for downloading, inspecting, converting, and managing local media files.

#### design goals

- provide both a desktop gui and cli.
- keep media-processing logic separate from the user interface.
- prefer established, actively maintained libraries and tools.
- keep the application local-first.
- avoid unnecessary dependencies and duplicated functionality.
- keep the interface simple, dark, and consistent.
- support future expansion without requiring a major architectural rewrite.

#### project philosophy

- windows-only.
- python-based.
- always-dark interface.
- no theme engine.
- no streaming or media-hosting functionality.
- no web interface.
- internet access only when an operation inherently requires it.
- gui and cli share the same underlying core.

#### non-goals

- a media streaming platform.
- a media hosting service.
- a web application.
- a full professional video-editing suite.
- a general-purpose operating system file manager.

---

### 2. platform and runtime

#### target platform

| component              | target             |
| ---------------------- | ------------------ |
| operating system       | windows 10/11, x64 |
| language               | python             |
| python implementation  | cpython            |
| initial python version | 3.13.9             |
| gui framework          | pyside6            |
| gui toolkit            | qt widgets         |
| packaging              | pyinstaller        |

python 3.13.9 is the initial development target. compatibility with python 3.14 is a future goal.

dependencies with native components should be isolated and checked before changing python versions. python upgrades should primarily involve creating an new virtual environment, reinstalling dependencies, running tests, and rebuilding the application.

---

### 3. application architecture

the application uses a shared-core architecture.

the gui and cli are separate interfaces that call the same backend services. neither interface should contain its own media-processing implementation.

#### architecture layers

###### interface layer

- desktop gui.
- command-line interface.

###### application layer

- task management.
- operation coordination.
- input validation.
- progress reporting.
- error handling.

###### service layer

- downloading.
- torrent management.
- conversion.
- media analysis.
- image operations.
- audio operations.
- video operations.
- metadata handling.

###### engine layer

- ffmpeg.
- ffprobe.
- yt-dlp.
- libtorrent.

###### infrastructure layer

- configuration.
- logging.
- file management.
- temporary storage.
- application data directories.

#### architectural rules

1. the core must not import gui modules.
2. the core must no depend on cli presentation libraries.
3. gui and cli operations must use the same service implementations.
4. long-running tasks must not block the gui thread.
5. external processes must be managed through dedicated engine wrappers.
6. errors should use consistent application-level types.
7. services should report progress through a common interface.
8. platform-specific functionality should be isolated where practical.

---

### 4. project structure

---

### 5. dependency specification

dependencies should be kept to a minimum. each dependency must have a clear purpose.

#### core dependencies

| dependency   | purpose                        |
| ------------ | ------------------------------ |
| pyside6      | desktop gui                    |
| pillow       | image loading and manipulation |
| yt-dlp       | online media downloading       |
| libtorrent   | bittorrent functionality       |
| mutagen      | audio metadata                 |
| platformdirs | application data directories   |
| send2trash   | safe file deletion             |
| rich         | cli formatting and progress    |

python's built-in `argparse` will handle cli argument parsing.

#### external tools

| tool    | purpose                                  |
| ------- | ---------------------------------------- |
| ffmpeg  | media conversion and processing          |
| ffprobe | media inspection and metadata extraction |

ffmpeg and ffprobe will be distribution as external executable rather than installed as python packages.

one shared ffmpeg distribution should be used by the application's processing services and yt-dlp.

the application should locate these executables through a centralized configurations or path-resolution service.

#### development dependencies

| dependency  | purpose                |
| ----------- | ---------------------- |
| pytest      | automated testing      |
| pytest-qt   | gui testing            |
| ruff        | linting and formatting |
| pyinstaller | application packaging  |

#### dependency management rules

- pin tested dependency version in the project's lock or requirements files.
- record third-party licenses.
- avoid add libraries that duplicate existing functionality.
- prefer maintained packages with available windows wheels.
- verify python 3.13 compatibility before adoption.
- test native dependencies before changing the target python version.

the availability of a compatible libtorrent wheel must be verified before implementing torrent functionality. building custom c++ bindings is not part of the project plan.

#### possible future dependencies

these may be considered if specific features require them:

| dependency | potential purpose                          |
| ---------- | ------------------------------------------ |
| numpy      | numerical operations and waveform analysis |
| pyav       | direct ffmpeg library access               |
| soundfile  | additional audio file support              |
| scipy      | advanced audio and signal processing       |

they should not be installed preemptively.

---

### 6. gui specification

the gui will use pyside6 with qt widgets.

#### interface principles

- dark interface only.
- no theme switching.
- no theme engine.
- simple navigation.
- consistent spacing and controls.
- clear operation status.
- avoid unnecessary panels and visual clutter.

#### main layout

the main window will contain:

1. a sidebar for navigation
2. a central workspace for the selected section
3. a task queue for active and completed operations
4. a status area for application-wide messages

#### planned sections

| section    | purpose                                 |
| ---------- | --------------------------------------- |
| downloader | direct and online media downloads       |
| torrents   | torrent downloads and management        |
| converter  | media format conversion                 |
| analyzer   | file information and technical metadata |
| images     | image inspection and basic operations   |
| audio      | audio inspection and processing         |
| video      | video inspection and processing         |
| settings   | application configuration               |

#### task queue

long-running operations should appear in a shared task queue

each task should support:

- name and operation type.
- current status.
- progress when available.
- destination or source information.
- error information when applicable.
- cancellation where supported.

the queue should distinguish between queued, running, completed, cancelled, and failed tasks.

#### threading

long-running operations must not run on the gui thread.

use qt's threading facilities or a suitable worker system to execute backend operations without freezing the interface.

gui updates must be delivered safely through qt signals and slots.

---

### 7. cli specification

the cli will use `argparse` for command parsing and rich for presentation.

it will call the same backend as the gui.

#### planned command groups

``````cli
xenon-122 download
xenon-122 torrent
xenon-122 convert
xenon-122 analyze
xenon-122 image
xenon-122 audio
xenon-122 video
xenon-122 config
``````

the exact command names and arguments will be finalized during implementation.

#### cli behavior

- provide useful help output.
- validate arguments before starting operations.
- display progress for supported operations.
- return meaningful exit codes.
- print actionable error messages.
- support batch operations where practical.
- avoid requiring the gui to be running.

the cli should remain usable in script and automation environments. rich formatting should degrade gracefully when output is redirected or used in a non-interactive terminal.

---

### 8. downloading

the downloader will support multiple download methods through separate backend services.

#### direct downloads

planned functionality:

- download files from direct urls.
- allow users to choose a destination.
- display progress when available.
- handle interrupted downloads where supported.
- validate completed downloads where practical.

#### yt-dlp integration

yt-dlp will handle supported online media sources.

planned functionality:

- accept supported urls.
- retrieve available format information.
- allow format selection.
- select an output location.
- report download and processing progress.
- pass the shared ffmpeg location to yt-dlp when required.

yt-dlp should be treated as an independently maintained dependency. its updates should not require an application release every time.

some extractors may require an additional javascript runtime. any such requirement should be documented and verified before being made part of the standard installation.

---

### 9. torrenting

torrent functionality will use python binding provided by libtorrent.

the application will act as a torrent client, not a torrent search engine or content-hosting service.

#### planned functionality

- open user-provided `.torrent` files.
- support magnet links.
- display torrent metadata.
- select files where supported.
- display download progress.
- pause and resume transfers.
- remove tasks.
- configure download destinations.
- report transfer status and errors.

torrent functionality must remain isolated from the gui and implemented through a backend service.

the application should not require users to interact directly with libtorrent apis.

---

### 10. media processing

ffmpeg will be the primary media-processing engine.

the application will invoke ffmpeg through managed subprocesses rather than duplicating its processing capabilities in python.

#### planned functionality

- convert between supported formats.
- extract audio from video.
- extract video streams where appropriate.
- merge compatible media streams.
- trim media.
- extract frames and thumbnails.
- compress media using selectable encoding settings.
- handle batch conversion.

operations should expose only options that can be validated and supported reliably.

#### process management

the ffmpeg wrapper should:

- locate the executable.
- construct commands safely.
- capture standard output and error output.
- parse progress information where available.
- support cancellation.
- report exit codes.
- provide useful error messages.

commands should be passed as argument lists rather than assembled into shell command strings.

---

### 11. media analysis

ffprobe will provide technical information about supported media files.

#### planned information

- file format and container.
- duration.
- file size.
- video codec.
- audio codec.
- resolution.
- frame rate.
- birate.
- audio sample rate.
- channel layout.
- stream information.
- metadata tags.

the analyzer should distinguish between information that in unavailable and information that is simply not applicable to a file.

analysis should not modify the original file.

---

### 12. image, audio, and video services

these services will provide file-specific functionality beyond general conversion.

#### images

initial scope:

- open and inspect supported image formats.
- display dimensions and metadata.
- convert image formats.
- resize images.
- rotate images.
- generate thumbnails.

pillow will provide the initial image-processing functionality.

#### audio

initial scope:

- inspect audio files.
- read metadata.
- convert audio formats through ffmpeg.
- extract audio from video.
- support basic playback.

mutagen will handle supported audio metadata.

#### video

initial scope:

- inspect video files.
- display technical information.
- generate thumbnails.
- convert video formats.
- extract audio.
- support basic playback.

qt multimedia will be evaluated for playback through pyside6.

qt multimedia may use its own multimedia backend and runtime components. it must not be assumed that the external ffmpeg executable automatically provides everything required for qt playback on windows.

playback compatibility and packaging must be tested separately.

---

### 13. configuration and storage

application configuration should use a centralized configuration service.

use platformdirs to locate appropriate windows application-data directories.

#### configuration

potential settings include:

- default download directory.
- default conversion directory.
- ffmpeg and ffprobe locations.
- temporary directory.
- download preferences.
- interface preferences.
- logging level.

the application should provide sensible defaults and validate configured paths.

#### temporary files

temporary files should be stored separately from user output.

the application should clean up its own temporary files when safe to do so.

it must not delete user files automatically.

#### history

operation history may be stored locally.

history should include useful task information without unnecessarily storing sensitive information.

---

### 14. error handling and logging

errors should be handled consistently across the gui and cli.

#### error categories

- invalid input.
- unsupported file format.
- missing dependency.
- missing executable.
- external process failure.
- network failure.
- permission failure.
- insufficient storage.
- cancelled operation.
- unexpected internal error.

#### logging

use python's built-in logging module.

logs should include:

- timestamp.
- severity.
- component.
- operation context.
- error details.

the gui should present readable error messages. detailed diagnostic information should remain available in logs.

sensitive information, including credentials and private url parameters, should not be written to logs unnecessarily.

---

### 15. testing

testing should cover backend functionality independently of the gui.

#### test categories

###### unit tests

- configuration.
- path handling.
- input validation.
- command construction.
- metadata parsing.
- error handling.

###### integration tests

- ffmpeg execution.
- ffprobe inspection.
- yt-dlp integration.
- libtorrent integration.
- file conversion.
- task cancellation.

###### gui tests

- main window.
- navigation.
- task queue.
- progress updates.
- error presentation.

###### cli tests

- argument parsing.
- help output.
- exit codes.
- backend innovation.
- error output.

tests should use small sample files and temporary directories. tests that require network access or external services should be separated from the normal local test suite.

---

### 16. packaging and releases

pyinstaller will be used to package the application for windows.

#### packaging goals

- produce a runnable windows application.
- include required python dependencies.
- include or locate required external executables.
- avoid requiring a separate python installation for end users.
- keep configuration and user data outside the application installation directory.

#### external binaries

ffmpeg and ffprobe will be distributed according to the selected build's license and redistribution requirements.

the exact build, configuration flags, source availability, and bundling third-party notices must be checked before redistribution.

qt and other third-party dependencies also have their own licensing and packaging requirements. these must be documented separately.

#### release process

a release should include:

- application version.
- windows architectures.
- installation or usage instructions.
- dependency and third-party license notices.
- known issues.
- changelog.

---

### 17. licensing

this project will use the gnu general public license v3.0.

the repository's `LICENSE.md` contains the project's gplv3 license text.

third-party dependencies and bundled executables must be reviewed individually. their licenses, notices, source-code obligations, and redistribution conditions must be respected.

the project must not assume that every dependency can be redistributed under the same conditions.

a third-party license inventory should be maintained in the `licenses/` directory.

---

### 18. future development

the following features are not part of the initial implementation scope.

they may be considered after the core application is stable.

#### possible additions

- lightweight video editing.
- lightweight audio editing.
- more advanced image editing.
- waveform visualization.
- additional metadata tools.
- more conversion presets.
- expanded batch processing.
- additional media format support.

future features should reuse the existing service and engine architecture rather than introducing separate processing system without a clear reason.

---

### 19. implementation priorities

development should proceed in stages.

#### stage 1 — foundation

- establish the source structure.
- set up dependency management.
- implement configuration and application paths.
- implement logging and error handling.
- establish the shared task system.

#### stage 2 — core media engines

- implement ffmpeg discovery and execution.
- implement ffprobe discovery and inspection.
- establish common progress reporting.
- add basic media analysis.

#### stage 3 — gui and cli

- build the main qt window.
- implement navigation.
- build the task queue.
- establish the cli entry point.
- connect both interfaces to shared services.

#### stage 4 — initial functionality

- implement direct downloads.
- integrate yt-dlp.
- implement basic conversion.
- implement image operations.
- implement audio and video inspection.

#### stage 5 — torrent support

- verify libtorrent compatibility.
- integrate the python bindings.
- implement torrent task management.
- test pause, resume, and cancellation.

#### stage 6 — testing and packaging

- expand automated tests.
- verify external executable handling.
- test qt multimedia playback and packaging.
- build the windows application.
- audit third-party license.
- prepare the first release.

---

### 20. project status

this document describes the intended architecture and development direction. it does not indicate that the listed features have already been implemented.

the initial project setup and repository documentation have been started as of writing this. feature implementation, dependency validation, testing, and packaging remain development tasks.

this document will not be updated.