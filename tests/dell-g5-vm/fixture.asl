// Synthetic WMI device for QEMU. No host firmware or devices are used.
DefinitionBlock ("", "SSDT", 2, "GLAC", "AWCCTEST", 1)
{
    Scope (\_SB)
    {
        Device (AWCC)
        {
            Name (_HID, "PNP0C14")
            Name (_UID, "AWCC-TEST")
            Name (_WDG, Buffer () {
                0xCE, 0x91, 0x05, 0xA7, 0x97, 0xA9, 0xDA, 0x11,
                0xB0, 0x12, 0xB6, 0x22, 0xA1, 0xEF, 0x54, 0x92,
                0x41, 0x58, 0x01, 0x02
            })
            Name (MODE, 0xA0)
            Method (WMAX, 3, Serialized)
            {
                CreateByteField (Arg2, 0, OPER)
                CreateByteField (Arg2, 1, IDXX)
                Switch (ToInteger (Arg1))
                {
                    Case (0x13) {
                        If (OPER == 1) { Return (One) }
                        If (OPER == 2) { Return (One) }
                    }
                    Case (0x14) {
                        Switch (ToInteger (OPER))
                        {
                            Case (2) { Return (0x03000101) }
                            Case (3) {
                                If (IDXX == 0) { Return (0x32) }
                                If (IDXX == 1) { Return (One) }
                                If (IDXX == 2) { Return (0xA3) }
                                If (IDXX == 3) { Return (0xA0) }
                                If (IDXX == 4) { Return (0xA1) }
                            }
                            Case (4) { Return (40) }
                            Case (5) { Return (1200) }
                            Case (8) { Return (700) }
                            Case (9) { Return (2000) }
                            Case (0x0B) { Return (MODE) }
                            Case (0x0C) { Return (0) }
                        }
                    }
                    Case (0x15) {
                        If (OPER == 1 && (IDXX == 0xA0 || IDXX == 0xA1 || IDXX == 0xA3)) {
                            MODE = IDXX
                            Return (Zero)
                        }
                    }
                    Case (0x25) { Return (Zero) }
                }
                Return (0xFFFFFFFF)
            }
        }
    }
}
