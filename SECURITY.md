# Security

MockupForge is a program for one person on one computer. It has no login.

- **Only this computer.** The server listens on `127.0.0.1` and refuses to start on another address. It sends nothing to the internet. The Windows launcher downloads Pillow and NumPy from pypi.org once if they are missing, after asking.
- **Other web pages are refused.** Requests need a local `Host` and, if the browser sends one, a matching `Origin`. Data must be sent as JSON or as a binary file, which other pages cannot do without permission.
- **Pictures are checked before unpacking:** PNG, JPEG and WebP only, at most 40 MB and 80 megapixels.
- **Template files (`.mfpack`)** may contain only four known file names and 200 MB unpacked. Nothing is extracted by name.
- **The page** may load only its own scripts and styles (Content Security Policy).
- **Your files are only read.** Batch output to a folder never overwrites an existing file.

## Reporting a vulnerability

Please use a private security advisory on GitHub and describe the steps to reproduce the problem.
