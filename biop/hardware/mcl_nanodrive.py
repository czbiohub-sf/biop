"""
Portions of this file inherits methods from Mad City Labs (MCL) DLL Madlib,
licensed under the LGPL 2.1 License.

The original license text is included in THIRD_PARTY_LICENSES/MCL_LGPL-2.1.txt.
"""

from ctypes import c_double, byref

# Import Nanodrive from path defined in configs/local/general.py
from biop.hardware.helpers.importer import import_module
from biop.configs.local.general import MCL_PY

Madlib, Nanodrive = import_module(MCL_PY, class_name="MCL_Nanodrive")


# Allow MCL_ND_Exceptions to be recognized in parent namespaces
MCL_ND_Exceptions = Madlib.MCL_ND_Exceptions


class MCL_In_Use_Exception(Exception):
    """Raise when MCL Usage Error occurs.

    This is associated with MCL_ND_Exceptions with error code -5.
    """

    pass


class NanodriveFix(Nanodrive):
    """Subclasses Nanodrive to fix a typo in get_commanded_position().

    Nanodrive is an API provided by Mad City Labs to drive their Nano-C50 piezo,
    as provided in MCL_Madlib_Wrapper.py within their SDK.

    Contact Mad City Labs for the SDK and see provided docs for more info.
    """
    def get_commanded_position(self, handle: int) -> float:
        """Finds the current commanded position for the X, Y, and Z axis.

        Based on homonymous function in Nanodrive library. That function is
        overrided here to correct a typo (present in 2025-provided SDK).

        Args:
            handle: Nano-Drive handle to be used
        """
        x_com = c_double()
        y_com = c_double()
        z_com = c_double()
        err = self.dll.MCL_GetCommandedPosition(
            byref(x_com), byref(y_com), byref(z_com), handle
        )
        if err != 0:
            raise MCL_ND_Exceptions(err)
        return x_com.value, y_com.value, z_com.value

    def exception_test(self, num):
        if num != 0:
            raise MCL_ND_Exceptions(num)
        return num
