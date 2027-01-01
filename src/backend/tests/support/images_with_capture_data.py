"""An EXIF block like the one of a phone, and the marker values to look for afterwards."""

from __future__ import annotations

from PIL import Image
from PIL.ExifTags import Base as ExifBase

#: Marker values embedded in the metadata fixtures. Tests assert on these
#: literally (as substrings of the encoded bytes), so a leak is detected even
#: when the leaking container is one Pillow does not parse back into ``info``.
CAMERA_MAKE = "TestCam"
CAMERA_MODEL = "SecretPhone X"
CAPTURE_TIME = "2026:08:04 12:34:56"
XMP_MARKER = b"<x:xmpmeta>secret-location</x:xmpmeta>"
#: 52°31'12" N, 13°24'36" E — Berlin, i.e. a real, resolvable position.
GPS_LATITUDE = (52.0, 31.0, 12.0)
GPS_LONGITUDE = (13.0, 24.0, 36.0)


def gps_exif() -> Image.Exif:
    """EXIF block with a resolvable GPS position, device identity and capture time."""
    exif = Image.Exif()
    exif[ExifBase.Make.value] = CAMERA_MAKE
    exif[ExifBase.Model.value] = CAMERA_MODEL
    exif[ExifBase.DateTime.value] = CAPTURE_TIME
    gps_ifd = exif.get_ifd(ExifBase.GPSInfo.value)
    gps_ifd[1] = "N"  # GPSLatitudeRef
    gps_ifd[2] = GPS_LATITUDE  # GPSLatitude
    gps_ifd[3] = "E"  # GPSLongitudeRef
    gps_ifd[4] = GPS_LONGITUDE  # GPSLongitude
    gps_ifd[5] = 0  # GPSAltitudeRef (above sea level)
    return exif
