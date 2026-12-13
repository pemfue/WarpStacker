# Example plug-in for WarpStacker: images saved with numpy.save (*.npy).
# Copy this file, change NAME / EXTENSIONS and read() for your own format.
import numpy as np

NAME = 'NumPy arrays (example plug-in)'
EXTENSIONS = ('.npy',)


def read(path):
    return np.load(path)


def info(path):
    return {'bayer': 'Mono'}
