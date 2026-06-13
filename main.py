from enum import Enum, auto
from dataclasses import dataclass, field
import random
import numpy as np
import pygame as pg

BUTTON_PX = 240
BUTTON_GAP = 10
MARGIN = 40
MIN_WINDOW_SIZE = (
    BUTTON_PX * 2 + BUTTON_GAP + MARGIN * 2,
    BUTTON_PX * 2 + BUTTON_GAP + MARGIN * 2,
)


class ButtonId(Enum):
    GREEN = auto()
    RED = auto()
    YELLOW = auto()
    BLUE = auto()


@dataclass(slots=True)
class Button:
    id: ButtonId
    base: pg.Color
    dark: pg.Color
    rect: pg.Rect = field(default_factory=lambda: pg.Rect(0, 0, BUTTON_PX, BUTTON_PX))


class GameState(Enum):
    SHOW_PAUSE = auto()  # breathing room before sequence playback starts
    SHOW_ON = auto()  # sequence button is lit
    SHOW_OFF = auto()  # delay between sequence buttons
    INPUT = auto()  # waiting for player click
    INPUT_FLASH_ON = auto()  # player's clicked button is lit
    INPUT_FLASH_OFF = auto()  # player's clicked button going dark
    FAIL = auto()


WHITE = pg.Color(255, 255, 255)
BLACK = pg.Color(0, 0, 0)
RED = pg.Color(255, 0, 0)
GREEN = pg.Color(0, 212, 0)
BLUE = pg.Color(0, 0, 255)
YELLOW = pg.Color(232, 232, 0)
DARK_RED = pg.Color(159, 0, 0)
DARK_BLUE = pg.Color(0, 0, 159)
DARK_GREEN = pg.Color(0, 159, 0)
DARK_YELLOW = pg.Color(120, 120, 0)

type Buttons = tuple[Button, Button, Button, Button]

BUTTONS: Buttons = (
    Button(ButtonId.GREEN, GREEN, DARK_GREEN),
    Button(ButtonId.RED, RED, DARK_RED),
    Button(ButtonId.YELLOW, YELLOW, DARK_YELLOW),
    Button(ButtonId.BLUE, BLUE, DARK_BLUE),
)


FREQUENCIES: dict[ButtonId, int] = {
    ButtonId.GREEN: 415,
    ButtonId.RED: 310,
    ButtonId.YELLOW: 252,
    ButtonId.BLUE: 209,
}

type Sounds = dict[ButtonId | str, pg.mixer.Sound]


def _create_sound(
    freq: float,
    duration: float,
    sample_rate: float,
    num_channels: int,
    volume: float = 0.7,
) -> pg.mixer.Sound:
    num_samples = int(sample_rate * duration)
    t = np.linspace(0, duration, num_samples, endpoint=False)

    # ADSR envelope -- sustained amplitude sits at ~55% of peak,
    # so any mid-play cut produces a much smaller discontinuity

    attack = int(sample_rate * 0.010)  # 10ms
    decay = int(sample_rate * 0.080)  # 80ms
    release = int(sample_rate * 0.020)  # 20ms
    sustain = 0.55

    d_end = min(attack + decay, num_samples - release)
    env = np.empty(num_samples)
    env[:attack] = np.linspace(0, 1, attack)
    env[attack:d_end] = np.linspace(1, sustain, d_end - attack)
    env[d_end : num_samples - release] = sustain
    env[-release:] = np.linspace(sustain, 0, release)

    mono = (np.sin(2 * np.pi * freq * t) * 32767 * volume * env).astype(np.int16)

    if num_channels > 1:
        waveform = np.column_stack([mono] * num_channels)
    else:
        waveform = mono

    return pg.sndarray.make_sound(waveform)


def init_sounds() -> Sounds | None:
    """Generate all game sounds. Returns None if mixer is unavailable."""
    info = pg.mixer.get_init()

    if info is None:
        print("No audio playback device found - running without sound")
        return None

    sample_rate, _, num_channels = info

    def beep(freq: float, duration: float, volume: float = 0.2) -> pg.mixer.Sound:
        return _create_sound(freq, duration, sample_rate, num_channels, volume)

    sounds: Sounds = {btn_id: beep(freq, 0.5) for btn_id, freq in FREQUENCIES.items()}
    sounds["error"] = beep(42, 1.0, volume=0.6)
    return sounds


def play_sound(sounds: Sounds | None, key: ButtonId | str) -> None:
    """Play a sound by ButtonId or string key. No-ops if sound is unavailable."""
    if sounds is None or key not in sounds:
        return
    sounds[key].play()


def draw_buttons(
    screen: pg.Surface,
    buttons: Buttons,
    *,
    highlight: ButtonId | None = None,
    hover: ButtonId | None = None,
) -> None:
    for btn in buttons:
        color = btn.base if highlight == btn.id else btn.dark
        pg.draw.rect(screen, color, btn.rect, border_radius=8)

        if hover == btn.id:
            pg.draw.rect(screen, WHITE, btn.rect, width=1, border_radius=8)


def get_button_at_pos(buttons: Buttons, pos: tuple[int, int]) -> ButtonId | None:
    for btn in buttons:
        if btn.rect.collidepoint(pos):
            return btn.id
    return None


def draw_score(screen: pg.Surface, score_surf: pg.Surface) -> None:
    center = screen.get_rect().center
    pg.draw.aacircle(screen, WHITE, center, 82)
    pg.draw.aacircle(screen, BLACK, center, 80)
    screen.blit(score_surf, score_surf.get_rect(center=center))


def build_game_over_screen(screen, big_font, normal_font, score) -> pg.Surface:
    screen_rect = screen.get_rect()
    game_over_surf = pg.Surface(screen_rect.size, pg.SRCALPHA)
    overlay = pg.Surface(screen_rect.size, pg.SRCALPHA)
    overlay.fill((160, 0, 0, 120))
    game_over_surf.blit(overlay, (0, 0))

    cx, cy = screen_rect.center
    for surf, cy_offset in (
        (big_font.render("GAME OVER", True, WHITE), -50),
        (normal_font.render(f"Score: {score}", True, WHITE), 20),
        (normal_font.render("Press R to restart", True, WHITE), 60),
    ):
        game_over_surf.blit(surf, surf.get_rect(center=(cx, cy + cy_offset)))

    return game_over_surf


def clamp_window_size(w: int, h: int) -> None:
    width = max(MIN_WINDOW_SIZE[0], w)
    height = max(MIN_WINDOW_SIZE[1], h)
    pg.display.set_mode((width, height), pg.RESIZABLE)


def update_button_rects(screen: pg.Surface, buttons: Buttons) -> None:
    cx, cy = screen.get_rect().center
    offset = BUTTON_GAP // 2 + BUTTON_PX // 2
    positions = ((-1, -1), (1, -1), (-1, 1), (1, 1))
    for button, (dx, dy) in zip(buttons, positions):
        button.rect.center = (cx + dx * offset, cy + dy * offset)


def main():
    pg.init()
    sounds = init_sounds()

    screen = pg.display.set_mode(MIN_WINDOW_SIZE, pg.RESIZABLE)
    pg.display.set_caption("Simon Says")
    clock = pg.time.Clock()

    score_font = pg.font.SysFont(None, 48)
    big_font = pg.font.SysFont(None, 80)
    normal_font = pg.font.SysFont(None, 36)

    update_button_rects(screen, BUTTONS)

    all_ids = [btn.id for btn in BUTTONS]

    # Game Data
    sequence: list[ButtonId] = []
    input_index: int = 0
    score: int = 0
    score_surf: pg.Surface = score_font.render("0", True, WHITE)
    game_over_surf: pg.Surface | None = None
    hover: ButtonId | None = None

    # State Machine
    state: GameState = GameState.SHOW_PAUSE
    timer: int = 0
    on_ms: int = 0
    off_ms: int = 0
    seq_show_index: int = 0
    flash_id: ButtonId | None = None
    input_correct: bool = False

    def begin_show_pause() -> None:
        nonlocal state, timer, input_index, on_ms, off_ms
        sequence.append(random.choice(all_ids))
        input_index = 0
        on_ms = max(150, 500 - score * 15)
        off_ms = max(50, 120 - score * 3)
        state = GameState.SHOW_PAUSE
        timer = pg.time.get_ticks() + 600

    def begin_show_on(index: int) -> None:
        nonlocal state, timer, seq_show_index, flash_id
        seq_show_index = index
        flash_id = sequence[index]
        play_sound(sounds, flash_id)
        state = GameState.SHOW_ON
        timer = pg.time.get_ticks() + on_ms

    begin_show_pause()

    running = True
    while running:
        now = pg.time.get_ticks()
        clicked: ButtonId | None = None

        for e in pg.event.get():
            if e.type == pg.QUIT:
                running = False

            elif e.type == pg.VIDEORESIZE:
                clamp_window_size(e.w, e.h)
                update_button_rects(screen, BUTTONS)
                game_over_surf = None

            elif e.type == pg.MOUSEMOTION:
                hover = get_button_at_pos(BUTTONS, e.pos)

            elif e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
                clicked = get_button_at_pos(BUTTONS, e.pos)

            elif e.type == pg.KEYDOWN and e.key == pg.K_r and state == GameState.FAIL:
                sequence.clear()
                score = 0
                score_surf = score_font.render("0", True, WHITE)
                flash_id = None
                begin_show_pause()

        # --- State Machine ---

        match state:
            case GameState.SHOW_PAUSE:
                if now >= timer:
                    begin_show_on(0)

            case GameState.SHOW_ON:
                if now >= timer:
                    flash_id = None
                    state = GameState.SHOW_OFF
                    timer = now + off_ms

            case GameState.SHOW_OFF:
                if now >= timer:
                    next_index = seq_show_index + 1
                    if next_index < len(sequence):
                        begin_show_on(next_index)
                    else:
                        state = GameState.INPUT

            case GameState.INPUT:
                if clicked is not None:
                    flash_id = clicked
                    input_correct = clicked == sequence[input_index]
                    play_sound(sounds, clicked if input_correct else "error")
                    state = GameState.INPUT_FLASH_ON
                    timer = now + 140

            case GameState.INPUT_FLASH_ON:
                if now >= timer:
                    flash_id = None
                    state = GameState.INPUT_FLASH_OFF
                    timer = now + 60

            case GameState.INPUT_FLASH_OFF:
                if now >= timer:
                    if not input_correct:
                        game_over_surf = None
                        state = GameState.FAIL
                    else:
                        input_index += 1
                        if input_index == len(sequence):
                            score += 1
                            score_surf = score_font.render(str(score), True, WHITE)
                            begin_show_pause()
                        else:
                            state = GameState.INPUT

        # --- Drawing ---

        screen.fill(BLACK)

        if state == GameState.FAIL:
            draw_buttons(screen, BUTTONS)
            if game_over_surf is None:
                game_over_surf = build_game_over_screen(
                    screen, big_font, normal_font, score
                )
            screen.blit(
                game_over_surf, game_over_surf.get_rect(center=screen.get_rect().center)
            )
        else:
            draw_buttons(
                screen,
                BUTTONS,
                highlight=flash_id,
                hover=hover if state == GameState.INPUT else None,
            )
            draw_score(screen, score_surf)

        pg.display.flip()
        clock.tick(60)

    pg.quit()


if __name__ == "__main__":
    main()
