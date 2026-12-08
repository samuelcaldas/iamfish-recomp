cmake_minimum_required(VERSION 3.16)
project(iamfish_runtime C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)

add_library(iamfish_runtime STATIC
    src/guest_mem.c
)

target_include_directories(iamfish_runtime PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)

if(IAMFISH_DESKTOP_TEST)
    add_executable(iamfish_test src/desktop_main.c)
    target_compile_definitions(iamfish_test PRIVATE IAMFISH_DESKTOP_TEST=1)
    target_link_libraries(iamfish_test PRIVATE iamfish_runtime)
endif()
