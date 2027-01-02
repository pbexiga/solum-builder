# solum-player and solum-player-render. Run by build.sh, which fetches what it needs and says
# where it is: JUCE_DIR, NAM_DIR, EIGEN_DIR, ENGINE_LIB (solum-engine), PLAYER_FLAGS.
cmake_minimum_required(VERSION 3.22)
project(SolumPlayer VERSION 0.1.0 LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(APPLE)
  enable_language(OBJC OBJCXX)
endif()

add_subdirectory(${JUCE_DIR} juce EXCLUDE_FROM_ALL)

add_library(solum-engine SHARED IMPORTED)
set_target_properties(solum-engine PROPERTIES IMPORTED_LOCATION ${ENGINE_LIB}
  INTERFACE_INCLUDE_DIRECTORIES ${CMAKE_CURRENT_SOURCE_DIR}/../engine)

# NAM's core: all of it, as its architectures register themselves by being linked in
file(GLOB_RECURSE NAM_SOURCES ${NAM_DIR}/NAM/*.cpp)
add_library(nam OBJECT ${NAM_SOURCES})
target_include_directories(nam SYSTEM PUBLIC
  ${NAM_DIR} ${NAM_DIR}/NAM ${EIGEN_DIR} ${NAM_DIR}/Dependencies/nlohmann)
target_compile_definitions(nam PRIVATE NAM_ENABLE_A2_FAST)  # as its own build has it
target_compile_options(nam PRIVATE -O3 ${PLAYER_FLAGS} -w)

juce_add_console_app(solum-player-render PRODUCT_NAME "solum-player-render")
target_sources(solum-player-render PRIVATE src/render.cpp)

juce_add_gui_app(solum-player PRODUCT_NAME "solum-player" COMPANY_NAME "Solum"
  BUNDLE_ID com.solumfx.solum-player
  MICROPHONE_PERMISSION_ENABLED TRUE
  MICROPHONE_PERMISSION_TEXT "solum-player plays your guitar, which comes in through your audio interface."
  PLIST_TO_MERGE "<plist><dict><key>CFBundleIconFile</key><string>solum-player.icns</string></dict></plist>")
target_sources(solum-player PRIVATE src/app.cpp)
# its icon (scripts/player_icon.py): a file of its own on a Mac, as JUCE's ICON_BIG has no small ones
if(APPLE)
  target_sources(solum-player PRIVATE data/icon/solum-player.icns)
  set_source_files_properties(data/icon/solum-player.icns PROPERTIES MACOSX_PACKAGE_LOCATION Resources)
endif()

# pictures of the window, for the tests: a console app, so it needs no screen
juce_add_console_app(solum-player-look PRODUCT_NAME "solum-player-look")
target_sources(solum-player-look PRIVATE src/look.cpp)
target_compile_definitions(solum-player-look PRIVATE JUCE_MODAL_LOOPS_PERMITTED=1)

# the window's letters and logo, the same as Solum Builder's
set(WEB ${CMAKE_CURRENT_SOURCE_DIR}/../web)
juce_add_binary_data(player-look NAMESPACE LookData HEADER_NAME LookData.h SOURCES
  ${WEB}/fonts/fahkwang/Fahkwang-Light.ttf ${WEB}/fonts/fahkwang/Fahkwang-ExtraLight.ttf
  ${WEB}/assets/brand/solum-logo-outlined.svg data/icon/solum-player.png
  data/themes/classic.png data/themes/backline.png data/themes/river.png)
foreach(app solum-player solum-player-look)
  target_sources(${app} PRIVATE
    src/about.cpp src/add_block.cpp src/advanced.cpp src/art.cpp src/boxes.cpp src/built_in.cpp src/card_choices.cpp src/cards.cpp src/chain_bar.cpp src/delay.cpp src/delay_card.cpp src/backline.cpp src/eq_screen.cpp src/gate_card.cpp src/glass.cpp src/global_eq.cpp src/in_out.cpp src/keys.cpp src/layout.cpp src/learner.cpp src/library.cpp
    src/library_window.cpp src/pick_block.cpp src/shelf_list.cpp
    src/lost_files.cpp src/out_meter.cpp src/panel.cpp src/passed_on.cpp src/passing.cpp src/preset_list.cpp src/presets.cpp src/river.cpp src/session.cpp src/sheets.cpp src/sound.cpp
    src/sound_card.cpp src/spectrum.cpp src/theme.cpp src/themes.cpp src/tuner.cpp src/views.cpp src/widgets.cpp src/window.cpp
    $<IF:$<PLATFORM_ID:Darwin>,src/calm.mm,src/calm.cpp>
    $<IF:$<PLATFORM_ID:Darwin>,src/howls.mm,src/howls.cpp>
    $<$<PLATFORM_ID:Linux>:src/jack.cpp>
    $<IF:$<PLATFORM_ID:Darwin>,src/workgroup.mm,src/workgroup.cpp>)
  target_link_libraries(${app} PRIVATE player-look juce::juce_audio_utils ${CMAKE_DL_LIBS})
endforeach()

# the guitars offered (scripts/player_guitar.py writes them)
juce_add_binary_data(player-data SOURCES data/guitar.json)
set_target_properties(player-data PROPERTIES POSITION_INDEPENDENT_CODE ON)

foreach(app solum-player solum-player-look solum-player-render)
  target_sources(${app} PRIVATE
    src/adds.cpp src/amp.cpp src/cab.cpp src/chain.cpp src/computer.cpp src/control.cpp src/echo.cpp src/edge.cpp src/eq.cpp src/filters.cpp src/gate.cpp src/guitar.cpp
    src/pedal.cpp src/pedal_file.cpp src/pitch.cpp src/preset.cpp src/reverb.cpp src/rig.cpp src/spring.cpp src/tank.cpp src/team.cpp src/trial.cpp src/wav.cpp)
  target_compile_options(${app} PRIVATE ${PLAYER_FLAGS})
  target_compile_definitions(${app} PRIVATE JUCE_WEB_BROWSER=0 JUCE_USE_CURL=0
    JUCE_JACK=$<PLATFORM_ID:Linux>  # a Mac has no JACK, and Core Audio needs none
    JUCE_JACK_CLIENT_NAME="solum-player"
    JUCE_APPLICATION_NAME_STRING="$<TARGET_PROPERTY:${app},JUCE_PRODUCT_NAME>"
    JUCE_APPLICATION_VERSION_STRING="$<TARGET_PROPERTY:${app},JUCE_VERSION>")
  target_link_libraries(${app} PRIVATE nam solum-engine player-data juce::juce_audio_formats juce::juce_cryptography juce::juce_dsp
    juce::juce_recommended_config_flags juce::juce_recommended_warning_flags)
  # solum-engine's library beside the program, or in the Mac app's Frameworks
  if(APPLE)
    set(paths "@executable_path/../Frameworks" "@executable_path")
  else()
    set(paths "$ORIGIN")
  endif()
  set_target_properties(${app} PROPERTIES BUILD_RPATH "${paths}" BUILD_WITH_INSTALL_RPATH OFF)
endforeach()
