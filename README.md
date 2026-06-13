# Simon Sequence Game

A simple Simon memory game written in Python using pygame-ce and NumPy, a recreation of the classic color-sequence memory game.

## Features

- Simon-style memory gameplay
- Randomly generated sequences
- Runtime audio synthesis with NumPy
- No external sound files required

## Technical Notes

Button tones are generated programmatically as sine waves using NumPy and converted into playable sounds through `pygame.sndarray`.

## Requirements

- Python 3.12+
- pygame-ce
- numpy

## Installation

```bash
pip install -r requirements.txt 
```

## Running

```bash
python main.py
```
