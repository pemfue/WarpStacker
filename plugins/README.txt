WarpStacker - reader plug-ins for image folders
================================================

WarpStacker can stack a folder of single images (e.g. Sun or Moon series from a DSLR or
mirrorless camera) like one video: button "Add folder…", drag & drop of the folder, or the folder
name on the command line. Built in are:
  TIFF / PNG / JPEG / BMP, FITS, camera raw (DNG, CR2, CR3, NEF, ARW, ...; needs the Python
  package rawpy, DNG also works with tifffile + imagecodecs or the program dcraw)

For any other format a small Python file in THIS folder is enough - WarpStacker does not have to
be changed. Every *.py file here is loaded at start (files starting with "_" are ignored). A
plug-in for an extension that is also built in takes precedence. Ready-made programs: put the
folder "plugins" next to WarpStacker.exe / WarpStacker; only modules contained in the program
(numpy, OpenCV) can be imported there. Another folder can be given with the environment
variable WARPSTACKER_PLUGINS.

Interface (see example_npy.py):

    NAME = 'My camera format'                 # shown in the log
    EXTENSIONS = ('.xyz', '.xyz2')             # file extensions, lower case

    def read(path):                            # required
        # return one image as numpy array:
        #   2D (height, width): mono, or raw Bayer data (not debayered)
        #   3D (height, width, 3): colour in OpenCV order B, G, R
        #   uint8 or uint16; float is accepted too (0..1 is scaled to 16 bit)
        ...

    def info(path):                            # optional, called for the first file
        # dict with any of:
        #   'bayer': 'RGGB', 'GRBG', 'GBRG', 'BGGR' or 'Mono'
        #   'bit_depth': 8 ... 16
        #   'time': datetime (with tzinfo = UTC or offset; without: local time)
        #           or seconds since 1970-01-01 UTC
        return {}

    def time(path):                            # optional, called for every file
        # recording time of this file (as 'time' above) - for derotation and the impact check
        return None

    NO_FORK = True                             # optional: reader may not be used in forked
                                               # processes (libraries with OpenMP)

All files of the folder with the most frequent supported extension are read, sorted by name
(numbers in the name sorted by value: img_2 before img_10). All images must have the same size.
