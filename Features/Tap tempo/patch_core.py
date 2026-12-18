#!/usr/bin/env python3
"""Build the SEQTRAK tap-tempo patch into a copy of the decompressed Program image.
All code is assembled at its RAM-alias execution address (ROM - 0x20090400 + 0x10000000)."""
import sys, struct
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
BASE = 0x20040000
def alias(rom): return rom - 0x20090400 + 0x10000000
def fo(rom): return rom - BASE
ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)
def asm(src, addr):
    enc, _ = ks.asm(src, addr)
    return bytes(enc)

# ---- fixed firmware addresses (ROM) ----
UPDATE, PAGE, BUTTON, PAD = 0x200a7df0, 0x200d890c, 0x200bccc0, 0x200d6dc8
BUMP, CANCEL = 0x200bcba4, 0x200bc8e8
DTOR_D1 = 0x200ad5d8            # manager destructor D1 (dead code) -> cave
FACTORY_SIZE_INSN = 0x200a7844  # movw r0,#0xa3c
OLD_SIZE, NEW_SIZE = 0xa3c, 0xa80
STATE_OFF = OLD_SIZE            # state lives in the manager's new tail
CAVE_START = DTOR_D1 + 4
CAVE_END = 0x200ade48           # next function (D0)

# Highest image byte the patcher needs to read or write. Used to reject
# truncated/foreign images with a clear error instead of struct.error.
REQUIRED_IMAGE_SIZE = max(
    fo(a) for a in (UPDATE, PAGE, BUTTON, PAD, FACTORY_SIZE_INSN, CAVE_END)
) + 4


class PatchError(ValueError):
    """Raised when the input image is not the supported OS 2.00.2 layout."""

def patch_image(stock_image, progress=None):
    """Patch a decompressed firmware image, reporting each internal milestone.

    progress, when supplied, is called with a human-readable status string.
    The messages are deliberately descriptive so a failed run shows the last
    completed operation without requiring the user to read the patch internals.
    """
    def note(message):
        if progress is not None:
            progress(message)

    note("Checking original firmware instruction signatures")
    if len(stock_image) < REQUIRED_IMAGE_SIZE:
        raise PatchError(
            f"firmware image too small: need at least {REQUIRED_IMAGE_SIZE:,} bytes, "
            f"got {len(stock_image):,}"
        )
    img = bytearray(stock_image)

    def rom_u32(a): return struct.unpack_from('<I', img, fo(a))[0]
    # sanity: original words we are about to replace
    orig = {
     UPDATE: 0xe92d4010,   # push {r4, lr}
     PAGE:   0xe92d40f0,   # push {r4-r7, lr}
     BUTTON: 0xe3510000,   # cmp r1,#0
     PAD:    0xe3510006,   # cmp r1,#6
     FACTORY_SIZE_INSN: 0xe3000a3c,
    }
    for a, w in orig.items():
        got = rom_u32(a)
        if got != w:
            raise PatchError(
                f"unexpected original word at {a:#x}: {got:#010x} != {w:#010x}"
            )
    note("Original firmware signatures match the expected OS 2.00.2 build")

    # ---- cave routines, assembled sequentially ----
    GET_STATE_SRC = f'''
        movw r4, #{STATE_OFF:#x}
        add  r4, r0, r4
        ldr  r1, [r4]
        movw r2, #0x5054
        movt r2, #0x5441
        cmp  r1, r2
        bxeq lr
        mov  r3, #0
        mov  r1, #0
    zl: str  r1, [r4, r3]
        add  r3, r3, #4
        cmp  r3, #0x40
        blo  zl
        str  r2, [r4]
        bx   lr
    '''
    def upd_src(GET): return f'''
        push {{r0-r12, lr}}
        bl   {GET:#x}
        ldr  r1, [r0, #8]
        ldr  r2, [r4, #4]
        add  r2, r2, r1
        str  r2, [r4, #4]
        ldr  r3, [r4, #0x10]
        cmp  r3, #0
        beq  fin
        ldr  r1, [r4, #0x18]
        sub  r1, r2, r1
        cmp  r1, #2000
        blo  fin
        mov  r3, #0
        str  r3, [r4, #0x10]
        str  r3, [r4, #0x1c]
    fin:
        pop  {{r0-r12, lr}}
        push {{r4, lr}}
        b    {alias(UPDATE)+4:#x}
    '''
    def page_src(GET): return f'''
        push {{r0-r12, lr}}
        mov  r5, r1
        ldr  r0, [r0]
        bl   {GET:#x}
        str  r5, [r4, #8]
        cmp  r5, #0
        bne  pdone
        mov  r1, #0
        str  r1, [r4, #0x10]
        str  r1, [r4, #0x1c]
    pdone:
        pop  {{r0-r12, lr}}
        push {{r4-r7, lr}}
        b    {alias(PAGE)+4:#x}
    '''
    def btn_src(GET): return f'''
        push {{r0-r12, lr}}
        cmp  r2, #0
        ble  bdone
        mov  r5, r1
        ldr  r0, [r0, #4]
        bl   {GET:#x}
        str  r5, [r4, #0xc]
        cmp  r5, #0
        bne  bdone
        mov  r1, #0
        str  r1, [r4, #0x10]
        str  r1, [r4, #0x1c]
    bdone:
        pop  {{r0-r12, lr}}
        cmp  r1, #0
        b    {alias(BUTTON)+4:#x}
    '''
    def pad_src(GET): return f'''
        push {{r0-r12, lr}}
        cmp  r2, #0
        beq  pout
        cmp  r1, #6
        bhi  pout
        mov  r6, r1
        ldr  r0, [r0, #4]
        mov  r8, r0
        bl   {GET:#x}
        ldr  r1, [r4, #8]
        ldr  r2, [r4, #0xc]
        orrs r1, r1, r2
        beq  pout
        ldr  r2, [r4, #0x10]
        cmp  r2, #0
        beq  skipchk
        ldr  r0, [r4, #4]
        ldr  r3, [r4, #0x18]
        sub  r0, r0, r3
        cmp  r0, #2000
        blo  skipchk
        mov  r2, #0
        str  r2, [r4, #0x10]
        str  r2, [r4, #0x1c]
    skipchk:
        mov  r1, #0x19
        mov  r1, r1, lsr r6
        and  r1, r1, #1
        ldr  r2, [r4, #0x10]
        cmp  r2, #0
        beq  setside
        ldr  r3, [r4, #0x14]
        cmp  r3, r1
        beq  rec
        mov  r2, #0
        str  r2, [r4, #0x10]
        str  r2, [r4, #0x1c]
    setside:
        str  r1, [r4, #0x14]
    rec:
        ldr  r0, [r4, #4]
        ldr  r2, [r4, #0x1c]
        add  r3, r4, #0x20
        str  r0, [r3, r2, lsl #2]
        str  r0, [r4, #0x18]
        add  r2, r2, #1
        and  r2, r2, #7
        str  r2, [r4, #0x1c]
        ldr  r3, [r4, #0x10]
        cmp  r3, #8
        addlo r3, r3, #1
        str  r3, [r4, #0x10]
        ldr  r1, [r4, #0xc]
        cmp  r1, #0
        beq  nocancel
        ldr  r0, [r8, #0x8c]
        mov  r1, #1
        bl   {alias(CANCEL):#x}
    nocancel:
        ldr  r3, [r4, #0x10]
        cmp  r3, #8
        blo  pout
        ldr  r2, [r4, #0x1c]
        add  r3, r4, #0x20
        ldr  r1, [r3, r2, lsl #2]
        ldr  r0, [r4, #0x18]
        subs r0, r0, r1
        beq  pout
        ldr  r1, [r4, #0x14]
        cmp  r1, #0
        movw r2, #0x68a0
        movt r2, #0x0006
        beq  haveK
        movw r2, #0x3450
        movt r2, #0x0003
    haveK:
        add  r2, r2, r0, lsr #1
        mov  r5, #0
        mov  r1, #0
        mov  r3, #32
    dloop:
        mov  r1, r1, lsl #1
        movs r2, r2, lsl #1
        orrcs r1, r1, #1
        cmp  r1, r0
        subhs r1, r1, r0
        mov  r5, r5, lsl #1
        orrhs r5, r5, #1
        subs r3, r3, #1
        bne  dloop
        ldr  r0, [r8, #0x8c]
        ldrh r1, [r0, #0x40]
        sub  r1, r5, r1
        mov  r2, #1
        bl   {alias(BUMP):#x}
    pout:
        pop  {{r0-r12, lr}}
        cmp  r1, #6
        b    {alias(PAD)+4:#x}
    '''
    cur = alias(CAVE_START)
    place = {}
    blobs = []
    def emit(name, make):
        nonlocal cur
        code = make(cur)
        place[name] = cur
        blobs.append((cur, code))
        cur += len(code)
        cur = (cur + 3) & ~3
    # get_state must be first so callers know its address
    # Assemble each cave routine separately so progress identifies the exact
    # routine being built if the assembler reports an error.
    note("Assembling tap-tempo helper routine (state initialization)")
    emit('get_state', lambda a: asm(GET_STATE_SRC, a))
    GET = place['get_state']
    note("Assembling periodic timer/update hook")
    emit('upd',  lambda a: asm(upd_src(GET),  a))
    note("Assembling PAGE-button hook")
    emit('page', lambda a: asm(page_src(GET), a))
    note("Assembling BPM-button hook")
    emit('btn',  lambda a: asm(btn_src(GET),  a))
    note("Assembling pad tap-detection and tempo-calculation hook")
    emit('pad',  lambda a: asm(pad_src(GET),  a))
    end_alias = cur
    if end_alias > alias(CAVE_END):
        raise PatchError(f"cave overflow: {end_alias:#x} > {alias(CAVE_END):#x}")
    note(f"Code-cave fit check passed ({end_alias-alias(CAVE_START)} of {CAVE_END-CAVE_START} bytes used)")

    # ---- write everything ----
    note("Writing assembled routines and redirecting firmware hooks")
    def put(rom, data): img[fo(rom):fo(rom)+len(data)] = data
    put(DTOR_D1, asm('bx lr', alias(DTOR_D1)))                       # D1 becomes a no-op destructor
    for a, code in blobs: put(a - 0x10000000 + 0x20090400, code)
    put(UPDATE, asm(f'b {place["upd"]:#x}',  alias(UPDATE)))
    put(PAGE,   asm(f'b {place["page"]:#x}', alias(PAGE)))
    put(BUTTON, asm(f'b {place["btn"]:#x}',  alias(BUTTON)))
    put(PAD,    asm(f'b {place["pad"]:#x}',  alias(PAD)))
    put(FACTORY_SIZE_INSN, asm(f'movw r0, #{NEW_SIZE:#x}', alias(FACTORY_SIZE_INSN)))
    note("Patch bytes written to the in-memory firmware image")
    return bytes(img)
