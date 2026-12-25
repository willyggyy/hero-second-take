// Everything the program needs from the hardware. hero3_screen.ino provides it for the real module, tests/module.cpp on the PC.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace board {

// screen, lying on its side
extern const int width, height;
void window(int x, int y, int w, int h);                     // the next pixels fill this area line by line
void pixels(const uint16_t *p, int n);                       // red 5 bits, green 6, blue 5
void light(int percent);

// hands
extern const bool touch;                                     // false: there is only the button
bool finger(int *x, int *y);
bool button();

uint32_t now();                                              // milliseconds since the start
uint64_t micros();
void wait(int ms);

// Wi-Fi: one connection to the camera at a time
enum Radio { SEARCHING, WRONG_PASSWORD, JOINED };
Radio radio();
extern const char *wifi_name, *camera_password;              // password "": ask the camera
bool open(int port, int ms);
bool write(const char *text, int n);
int read(uint8_t *to, int n, int ms);                        // number of bytes; 0: closed, or nothing came in time
void close();

// movement sensor (MPU6050 on a GY-521) and memory card of the module; only gyro.cpp uses these, in a task of its own
bool sensor_write(uint8_t reg, uint8_t value);
bool sensor_read(uint8_t reg, uint8_t *to, int n);           // up to 120 bytes
bool file_open(const char *name);                            // makes a new file in gyro/
bool file_write(const char *text, int n);
void file_close(const char *name);                           // the final name; an older file of that name is kept as name_1
}
