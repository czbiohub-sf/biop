from setuptools import setup, find_packages

setup(
    name="biop",
    version="1.1",
    packages=find_packages(),
    install_requires=[
        "zaber_motion",
        "tqdm",
        "argparse",  # not native for Python < 3.2
        "matplotlib",
        "numpy",
        "opencv-python",
        "natsort",
        "PyQt5",
        "vmbpy",
        "qimage2ndarray",
        # 'scipy', # for piezo validation scripts only
        # 'pandas', # for piezo validation scripts only
        "uxibxx-io-board @ git+https://github.com/czbiohub-sf/uxibxx-io-board.git#subdirectory=driver",  # valve controller
        "dnx64 @ git+https://github.com/dino-lite/DNX64-Python-API.git",  # Dino-Lite API, doesn't include DLLs (contact vendor)
    ],
)
