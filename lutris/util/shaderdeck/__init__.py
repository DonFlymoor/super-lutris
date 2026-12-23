"""The parts of ShaderDeck that install and update ReShade, RenoDX, shader packs and add-ons.

Copied from https://github.com/GreatDanish1026/ShaderDeck at 21b7d71 (2026-12-20), Copyright ShaderDeck contributors,
GPL-3.0-or-later. Only these things are different, so that a newer version can be copied over it:
 - net.urlopen() is used for downloads, instead of making all of the program's downloads HTTPS-only
 - the resources are in this package
 - discovery.py only has the functions that look at a game folder

lutris/util/reshade.py connects it to Lutris.
"""

__version__ = "1.0.0"
