cmake_minimum_required(VERSION 3.16)
project(iamfish_android C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

add_subdirectory(${CMAKE_CURRENT_SOURCE_DIR}/../runtime ${CMAKE_CURRENT_BINARY_DIR}/runtime)

add_library(iamfish SHARED
    src/android_main.c
)

target_link_libraries(iamfish PRIVATE
    iamfish_runtime
    log
    android
)
