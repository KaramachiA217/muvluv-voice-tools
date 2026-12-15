# AgeReVerse rUGP parser subset

Source: https://github.com/RepressedAlliance/AgeReVerse

Reviewed upstream revision: `a792512b75a22207aa064da2f8e965427c608d45`

This directory contains the minimal MIT-licensed runtime subset used by
`muv_voice`: the RIO, RUO, CRSA, crypto, VM pool, and VM stream helpers plus
the object-directory decoder they import. Local extensions add ML/MLA schema
descriptors and `CMN_Time_Bezier` / `CNormalCamera` handling.

The upstream license is in `LICENSE`. `tools/catalog/rio_inventory.py` is a
port of MIT-licensed GARbro code and retains its original notice. No game
archives, decrypted scripts, dialogue, audio, caches, or generated mappings
are included.
