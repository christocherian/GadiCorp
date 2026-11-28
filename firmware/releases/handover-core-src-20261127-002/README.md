# handover-core-src-20261127-002

Status: **SOURCE_ONLY_NOT_FLASHABLE**. Hardware qualification has not been performed.

Restore source: extract source.zip to a fresh directory inside firmware/. In ModusToolbox Project Creator, select KIT_PSE84_EVAL_EPC2 and Browse for application -> extracted app; create the generated project inside firmware/mtb_workspace. Build GCC_ARM Debug hardfp using firmware/build_target.ps1 -ProjectPath <generated-path>. Program only the verified combined application for the lab board's existing QSPI boot configuration; keep its provisioning unchanged. Close Tera Term/bridge before the qualification probe; reset -> unbound/CHECKING -> fresh relay binding -> sync_policy. Run hardware_checks/slot1.md then slot2.md. Do not restore a previous boot nonce or queued command.

This checkpoint does not certify a working mask hook, actual audio, desk-diff capture or ADC. If no combined.hex is present, there is no firmware binary to flash.
