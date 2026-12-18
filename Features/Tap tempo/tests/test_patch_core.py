"""Offline tests for the ARM patch, using a synthetic firmware image.

These tests never touch real firmware or hardware. They build a minimal image
containing only the instruction words patch_core expects, then verify that the
patch is deterministic, lands only in approved regions, and rejects images that
do not match the supported OS 2.00.2 layout.
"""
import struct

import pytest

import patch_core as pc


ORIGINAL_WORDS = {
    pc.UPDATE: 0xE92D4010,   # push {r4, lr}
    pc.PAGE: 0xE92D40F0,     # push {r4-r7, lr}
    pc.BUTTON: 0xE3510000,   # cmp r1, #0
    pc.PAD: 0xE3510006,      # cmp r1, #6
    pc.FACTORY_SIZE_INSN: 0xE3000A3C,
}


def synthetic_image() -> bytes:
    """Smallest image that covers every patch site, with valid signature words."""
    last_site = max(pc.fo(rom) for rom in ORIGINAL_WORDS)
    size = last_site + 0x1000
    img = bytearray(size)
    img[:5] = b"#8Z33"
    for rom, word in ORIGINAL_WORDS.items():
        struct.pack_into("<I", img, pc.fo(rom), word)
    return bytes(img)


def word_at(img: bytes, rom: int) -> int:
    return struct.unpack_from("<I", img, pc.fo(rom))[0]


def test_patch_preserves_image_size_and_is_deterministic():
    image = synthetic_image()
    first = pc.patch_image(image)
    second = pc.patch_image(image)
    assert len(first) == len(image)
    assert first == second


def test_input_image_is_not_mutated():
    image = synthetic_image()
    before = bytes(image)
    pc.patch_image(image)
    assert image == before


def test_hook_sites_become_arm_branches():
    patched = pc.patch_image(synthetic_image())
    for site in (pc.UPDATE, pc.PAGE, pc.BUTTON, pc.PAD):
        word = word_at(patched, site)
        assert word & 0x0E000000 == 0x0A000000, f"{site:#x} is not an ARM B instruction: {word:#010x}"


def test_manager_size_allocation_is_enlarged():
    patched = pc.patch_image(synthetic_image())
    # movw r0, #0xa80 (state tail added to the manager allocation)
    assert word_at(patched, pc.FACTORY_SIZE_INSN) == 0xE3000A80


def test_dead_destructor_is_neutralized():
    patched = pc.patch_image(synthetic_image())
    assert word_at(patched, pc.DTOR_D1) == 0xE12FFF1E  # bx lr


def test_only_approved_regions_change():
    image = synthetic_image()
    patched = pc.patch_image(image)
    allowed = set(range(pc.fo(pc.DTOR_D1), pc.fo(pc.CAVE_END)))
    for site in (pc.UPDATE, pc.PAGE, pc.BUTTON, pc.PAD, pc.FACTORY_SIZE_INSN):
        allowed.update(range(pc.fo(site), pc.fo(site) + 4))
    changed = {i for i, (a, b) in enumerate(zip(image, patched)) if a != b}
    assert changed, "patch changed nothing"
    unexpected = sorted(changed - allowed)
    assert not unexpected, f"bytes changed outside approved regions: {unexpected[:16]}"


def test_rejects_unexpected_original_instruction():
    image = bytearray(synthetic_image())
    struct.pack_into("<I", image, pc.fo(pc.PAD), 0xE3510007)
    with pytest.raises(ValueError, match="unexpected original word"):
        pc.patch_image(bytes(image))


def test_rejects_truncated_image():
    with pytest.raises(ValueError, match="too small"):
        pc.patch_image(b"#8Z33" + b"\x00" * 64)


def test_cave_capacity_constant_is_consistent():
    assert pc.CAVE_START < pc.CAVE_END
    assert pc.NEW_SIZE > pc.OLD_SIZE
    assert pc.STATE_OFF == pc.OLD_SIZE
