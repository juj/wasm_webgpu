#include "lib_webgpu.h"
#include <assert.h>
#include <stdio.h>

int main()
{
  WGPU_TEXTURE_FORMAT fmt = navigator_gpu_get_preferred_canvas_format();
  printf("navigator_gpu_get_preferred_canvas_format() returned %d (BGRA8UNORM=%d, RGBA8UNORM=%d)\n", fmt, WGPU_TEXTURE_FORMAT_BGRA8UNORM, WGPU_TEXTURE_FORMAT_RGBA8UNORM);
  assert(fmt != WGPU_TEXTURE_FORMAT_INVALID);
  assert(fmt > 0);
  assert(fmt < WGPU_TEXTURE_FORMAT_LAST_VALUE);

  assert(fmt == WGPU_TEXTURE_FORMAT_BGRA8UNORM || fmt == WGPU_TEXTURE_FORMAT_RGBA8UNORM);

  EM_ASM(window.close());
}
