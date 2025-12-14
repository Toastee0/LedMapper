"""LED Position Plotting Utilities"""
import io
import logging
from typing import List, Dict, Optional
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
import numpy as np
import cv2

logger = logging.getLogger(__name__)


def plot_led_positions(
    led_positions: List[Dict],
    invert_y: bool = True,
    annotate: bool = True,
    dpi: int = 100
) -> bytes:
    """
    Plot LED positions on a Cartesian grid.

    Args:
        led_positions: List of dicts with 'index', 'x', 'y', 'brightness'
        invert_y: Set True if coordinates come from image space (top-left origin)
        annotate: Label each point with its LED index
        dpi: Resolution for the output image

    Returns:
        PNG image as bytes
    """
    if not led_positions:
        logger.warning("No LED positions to plot")
        # Return empty plot
        fig = plt.figure(figsize=(10, 8))
        plt.text(0.5, 0.5, 'No LED positions to plot',
                ha='center', va='center', fontsize=14)
        plt.xlim(0, 1)
        plt.ylim(0, 1)
    else:
        xs = []
        ys = []
        labels = []

        for pos in led_positions:
            idx = pos['index']
            x = pos['x']
            y = pos['y']
            xs.append(x)
            ys.append(y)
            labels.append(idx)

        fig = plt.figure(figsize=(12, 10))
        ax = plt.gca()

        # Plot points
        plt.scatter(xs, ys, c='blue', s=100, alpha=0.6, edgecolors='black', linewidth=1)

        # Annotate with LED indices
        if annotate:
            for x, y, idx in zip(xs, ys, labels):
                plt.text(x, y, str(idx), fontsize=9, ha='center', va='center',
                        color='white', weight='bold',
                        bbox=dict(boxstyle='round,pad=0.3', facecolor='red', alpha=0.7))

        # Draw lines connecting LEDs in sequence
        if len(xs) > 1:
            plt.plot(xs, ys, 'r-', alpha=0.3, linewidth=1, label='LED chain order')

        if invert_y:
            plt.gca().invert_yaxis()

        plt.xlabel("X (pixels)", fontsize=12)
        plt.ylabel("Y (pixels)", fontsize=12)
        plt.title(f"LED Layout - Cartesian Grid ({len(led_positions)} LEDs)", fontsize=14, weight='bold')
        plt.grid(True, alpha=0.3)
        plt.axis("equal")
        plt.legend()
        plt.tight_layout()

    # Save to bytes buffer
    buf = io.BytesIO()
    plt.savefig(buf, format='png', dpi=dpi, bbox_inches='tight')
    plt.close(fig)
    buf.seek(0)

    logger.info(f"Generated plot for {len(led_positions)} LEDs")

    return buf.read()


def plot_led_positions_with_stats(
    led_positions: List[Dict],
    invert_y: bool = True,
    dpi: int = 100
) -> bytes:
    """
    Plot LED positions with statistics panel.

    Args:
        led_positions: List of dicts with 'index', 'x', 'y', 'brightness'
        invert_y: Set True if coordinates come from image space (top-left origin)
        dpi: Resolution for the output image

    Returns:
        PNG image as bytes
    """
    if not led_positions:
        return plot_led_positions(led_positions, invert_y, True, dpi)

    xs = np.array([pos['x'] for pos in led_positions])
    ys = np.array([pos['y'] for pos in led_positions])
    labels = [pos['index'] for pos in led_positions]
    brightnesses = [pos.get('brightness', 0) for pos in led_positions]

    # Create figure with subplots
    fig = plt.figure(figsize=(16, 10))
    gs = fig.add_gridspec(2, 2, height_ratios=[3, 1], hspace=0.3, wspace=0.3)

    # Main plot
    ax_main = fig.add_subplot(gs[0, :])
    scatter = ax_main.scatter(xs, ys, c=brightnesses, s=100, alpha=0.6,
                             edgecolors='black', linewidth=1, cmap='hot')

    # Annotate
    for x, y, idx in zip(xs, ys, labels):
        ax_main.text(x, y, str(idx), fontsize=8, ha='center', va='center',
                    color='white', weight='bold',
                    bbox=dict(boxstyle='round,pad=0.2', facecolor='blue', alpha=0.5))

    # Draw connection lines
    if len(xs) > 1:
        ax_main.plot(xs, ys, 'b-', alpha=0.2, linewidth=1)

    if invert_y:
        ax_main.invert_yaxis()

    ax_main.set_xlabel("X (pixels)", fontsize=12)
    ax_main.set_ylabel("Y (pixels)", fontsize=12)
    ax_main.set_title(f"LED Layout - {len(led_positions)} LEDs", fontsize=14, weight='bold')
    ax_main.grid(True, alpha=0.3)
    ax_main.axis("equal")

    # Add colorbar for brightness
    cbar = plt.colorbar(scatter, ax=ax_main)
    cbar.set_label('Brightness', rotation=270, labelpad=20)

    # Statistics panel - Brightness distribution
    ax_bright = fig.add_subplot(gs[1, 0])
    ax_bright.hist(brightnesses, bins=20, color='orange', alpha=0.7, edgecolor='black')
    ax_bright.set_xlabel('Brightness')
    ax_bright.set_ylabel('Count')
    ax_bright.set_title('Brightness Distribution')
    ax_bright.grid(True, alpha=0.3)

    # Statistics panel - Distance between consecutive LEDs
    ax_dist = fig.add_subplot(gs[1, 1])
    if len(xs) > 1:
        distances = []
        for i in range(len(xs) - 1):
            dist = np.sqrt((xs[i+1] - xs[i])**2 + (ys[i+1] - ys[i])**2)
            distances.append(dist)

        ax_dist.plot(range(len(distances)), distances, 'g-o', alpha=0.6)
        ax_dist.set_xlabel('LED Index')
        ax_dist.set_ylabel('Distance to Next (px)')
        ax_dist.set_title('Inter-LED Spacing')
        ax_dist.grid(True, alpha=0.3)

        # Add stats text
        mean_dist = np.mean(distances)
        std_dist = np.std(distances)
        ax_dist.axhline(mean_dist, color='r', linestyle='--', alpha=0.5,
                       label=f'Mean: {mean_dist:.1f}px')
        ax_dist.legend()
    else:
        ax_dist.text(0.5, 0.5, 'Need 2+ LEDs', ha='center', va='center')

    plt.tight_layout()

    # Save to bytes buffer
    buf = io.BytesIO()
    plt.savefig(buf, format='png', dpi=dpi, bbox_inches='tight')
    plt.close(fig)
    buf.seek(0)

    logger.info(f"Generated plot with stats for {len(led_positions)} LEDs")

    return buf.read()


def overlay_led_positions_on_frame(
    led_positions: List[Dict],
    frame: np.ndarray,
    show_indices: bool = True,
    show_connections: bool = True
) -> bytes:
    """
    Overlay detected LED positions on the camera frame.

    Args:
        led_positions: List of dicts with 'index', 'x', 'y', 'brightness'
        frame: Camera frame (BGR format from OpenCV)
        show_indices: Draw LED index numbers
        show_connections: Draw lines connecting LEDs in sequence

    Returns:
        PNG image as bytes
    """
    if frame is None or frame.size == 0:
        logger.error("Invalid frame provided")
        # Return empty image
        empty = np.zeros((480, 640, 3), dtype=np.uint8)
        _, buffer = cv2.imencode('.png', empty)
        return buffer.tobytes()

    # Make a copy so we don't modify the original
    overlay_frame = frame.copy()

    if not led_positions:
        logger.warning("No LED positions to overlay")
        _, buffer = cv2.imencode('.png', overlay_frame)
        return buffer.tobytes()

    # Draw connection lines first (so they appear under circles)
    if show_connections and len(led_positions) > 1:
        for i in range(len(led_positions) - 1):
            pt1 = (int(led_positions[i]['x']), int(led_positions[i]['y']))
            pt2 = (int(led_positions[i + 1]['x']), int(led_positions[i + 1]['y']))
            cv2.line(overlay_frame, pt1, pt2, (0, 255, 255), 2)  # Yellow line

    # Draw LED positions
    for pos in led_positions:
        x = int(pos['x'])
        y = int(pos['y'])
        index = pos['index']
        brightness = pos.get('brightness', 255)

        # Circle color based on brightness (hotter = brighter)
        intensity = int(min(255, brightness))
        color = (0, intensity, intensity)  # Cyan to red gradient

        # Draw outer circle
        cv2.circle(overlay_frame, (x, y), 15, color, 2)
        # Draw center point
        cv2.circle(overlay_frame, (x, y), 3, (0, 0, 255), -1)  # Red center

        # Draw index number
        if show_indices:
            text = str(index)
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.6
            thickness = 2

            # Get text size for background box
            (text_width, text_height), baseline = cv2.getTextSize(text, font, font_scale, thickness)

            # Draw background box
            box_x1 = x - text_width // 2 - 3
            box_y1 = y - 25 - text_height
            box_x2 = x + text_width // 2 + 3
            box_y2 = y - 25 + baseline

            cv2.rectangle(overlay_frame, (box_x1, box_y1), (box_x2, box_y2), (0, 0, 0), -1)
            cv2.rectangle(overlay_frame, (box_x1, box_y1), (box_x2, box_y2), (255, 255, 255), 1)

            # Draw text
            text_x = x - text_width // 2
            text_y = y - 25
            cv2.putText(overlay_frame, text, (text_x, text_y), font, font_scale, (255, 255, 255), thickness)

    # Add title
    cv2.putText(overlay_frame, f"LED Positions: {len(led_positions)} detected",
                (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 2)

    # Encode to PNG
    _, buffer = cv2.imencode('.png', overlay_frame)

    logger.info(f"Generated overlay for {len(led_positions)} LEDs on frame {frame.shape}")

    return buffer.tobytes()
