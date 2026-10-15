#include "engine/engine.h"
#include "assets.h"

static blit_surface_t icon;
static bool icon_loaded;
static blit_point_t player = {76, 56};
static bool alternate_colour;

void init(uint32_t time) {
    (void)time;
    blit_set_screen_mode(BLIT_SCREEN_MODE_LORES);
    if (!blit_set_save_identity("@SAVE_ID@"))
        blit_debug("Save capability unavailable");
    icon_loaded = blit_surface_load_sized(&icon, asset_icon, asset_icon_length);
}

int update(uint32_t time) {
    (void)time;
    if (blit_buttons_state(BLIT_BUTTON_DPAD_LEFT)) --player.x;
    if (blit_buttons_state(BLIT_BUTTON_DPAD_RIGHT)) ++player.x;
    if (blit_buttons_state(BLIT_BUTTON_DPAD_UP)) --player.y;
    if (blit_buttons_state(BLIT_BUTTON_DPAD_DOWN)) ++player.y;
    if (player.x < 0) player.x = 0;
    if (player.y < 0) player.y = 0;
    if (player.x > blit_fb.bounds.w - 8) player.x = blit_fb.bounds.w - 8;
    if (player.y > blit_fb.bounds.h - 8) player.y = blit_fb.bounds.h - 8;
    if (blit_buttons_pressed(BLIT_BUTTON_A)) alternate_colour = !alternate_colour;
    return 0;
}

void render(uint32_t time) {
    (void)time;
    blit_fb.pen = alternate_colour ? blit_pen_init(30, 15, 45, 255) : blit_pen_init(8, 20, 30, 255);
    blit_surface_clear(&blit_fb);
    if (icon_loaded)
        blit_surface_blit(&blit_fb, &icon, blit_rect_init(0, 0, 8, 8), player, 0);
    blit_fb.pen = blit_pen_init(255, 255, 255, 255);
    blit_surface_text(&blit_fb, @TITLE_C@, &blit_minimal_font, blit_point_init(4, 4), true, BLIT_ALIGN_LEFT);
    blit_surface_text(&blit_fb, "D-pad: move\nA: change colour", &blit_minimal_font,
                      blit_point_init(4, 94), true, BLIT_ALIGN_LEFT);
}
