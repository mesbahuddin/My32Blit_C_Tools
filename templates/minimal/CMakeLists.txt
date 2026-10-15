cmake_minimum_required(VERSION 3.22)
project(@NAME@ C ASM)

set(BLIT_SDK_PATH "@SDK_PATH@" CACHE PATH "32Blit C SDK checkout")
include("${BLIT_SDK_PATH}/My32Blit_C.cmake")
blit_executable(${PROJECT_NAME} "game.c;syscalls.c" "${CMAKE_CURRENT_SOURCE_DIR}/metadata.yml")
blit_assets_yaml(${PROJECT_NAME} "${CMAKE_CURRENT_SOURCE_DIR}/assets.yml")
