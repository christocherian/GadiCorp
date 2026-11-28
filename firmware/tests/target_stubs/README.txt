HOST SYNTAX/TYPE CHECK ONLY. These are NOT the vendor headers: just enough declarations (copied names, guessed
types) for TinyCC to compile ho_board.c / ho_pdm.c and catch our own typos before the Live Lab build.
A pass here says nothing about the real PDL/FreeRTOS/VGLite APIs; the real check is the ModusToolbox build.
Used by firmware/tests/check_target_sources.py.
