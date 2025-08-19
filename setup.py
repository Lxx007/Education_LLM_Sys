from setuptools import setup
from Cython.Build import cythonize

setup(
    ext_modules=cythonize([
        "AI_Graph.pyx"
    ], language_level=3)
)