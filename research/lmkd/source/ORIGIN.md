# Where these files come from

They are an unmodified copy of Android's low memory killer daemon (lmkd) as Qualcomm ships it
for Android 13, kept here so that the line numbers in `../ANALYSIS.md` stay valid.

- Repository: https://github.com/AOSPA/android_system_memory_lmkd, branch `topaz`
- Commit: `99fa1b7eee7c5b7d2e77f6bd907d33c19cb293ce` (2023-07-20)
- That branch merges the CodeLinaro tag `LA.QSSI.13.0.r1-10700-qssi.0` of
  `platform/system/memory/lmkd`, which is Qualcomm's version of the AOSP daemon.
- The `tests/` folder and the git metadata were left out. Nothing else was changed.

Licence: Apache License 2.0, see the header of each file and `LICENSE-Apache-2.0.txt`.
Copyright The Android Open Source Project and the contributors named in the files.
These files are not part of AynRamScript and are not covered by its MIT licence.

The plain AOSP version used for comparison in the analysis is
https://github.com/LineageOS/android_system_memory_lmkd, branch `lineage-20.0`, commit
`f0efa130377e7e067e203e66c17d8ef87b9e6768` (AOSP tag `android-13.0.0_r35`). It is not copied here.
