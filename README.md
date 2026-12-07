# NERO Mobile Platform

Generate and compare two aluminum mobile-base layouts for an AgileX NERO robot arm. Both designs use rear hub drives and removable electronics trays; one has a single front caster and the other has two.

## Getting started

Python 3.12 and the pinned dependencies in requirements.txt. Geometry uses OpenCascade; drawings use ezdxf. Rendering and guide generation require the remaining listed packages.

Run from the repository root:

```sh
python -m pip install -r requirements.txt
python chassis.py
python figures.py
python design_guide.py
```

## Project structure

`chassis.py` generates geometry. `sizing.py` calculates mass and stability cases. `figures.py` creates illustrations, `design_guide.py` creates the guide, and `compact_study.py` preserves an earlier comparison.

## Configuration

The root workflow covers the two rear-driven bases. `designs/chassis-studies/` preserves the earlier four-wheel, triangular omnidirectional, lift and camera-mount designs. Those generators may require baseline design JSON and supplier geometry from the working design folder.
