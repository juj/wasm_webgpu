// Verifies that the uncaptured-error callback registered via wgpu_device_set_uncapturederror_callback() is invoked with WGPU_ERROR_TYPE_VALIDATION and a non-empty message when an uncaptured validation error is delivered to the device.
//
// Note: Browsers are not required to deliver real uncaptured errors as 'uncapturederror' events.
// The spec marks the event as a telemetry mechanism that user agents may throttle or omit entirely
// ("they won't necessarily be dispatched for all uncaptured errors ... Prefer using pushErrorScope()
// and popErrorScope() in those cases"), and e.g. recent Chrome no longer dispatches the event for
// real validation errors at all. To keep this test deterministic across browsers, a synthetic
// GPUUncapturedErrorEvent carrying a GPUValidationError is dispatched on the device, which reliably
// exercises the library's callback plumbing.
// flags: -sEXIT_RUNTIME=0

#include "lib_webgpu.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static int gotCallback = 0;

void OnUncapturedError(WGpuDevice device, WGPU_ERROR_TYPE errorType, const char *errorMessage, void *userData)
{
  printf("Uncaptured error: type=%d msg=%s\n", errorType, errorMessage ? errorMessage : "(null)");
  assert(wgpu_is_device(device));
  assert(userData == (void*)88);
  assert(errorType == WGPU_ERROR_TYPE_VALIDATION);
  assert(errorMessage && strlen(errorMessage) > 0);

  gotCallback = 1;
}

void ObtainedWebGpuDevice(WGpuDevice device, void *userData)
{
  wgpu_device_set_uncapturederror_callback(device, OnUncapturedError, (void*)88);

  // dispatchEvent() invokes the uncapturederror handler synchronously.
  EM_ASM(
    wgpu[$0].dispatchEvent(new GPUUncapturedErrorEvent('uncapturederror', { 'error': new GPUValidationError('A synthetic uncaptured validation error.') }));
  , device);

  assert(gotCallback);

  EM_ASM(window.close());
}

void ObtainedWebGpuAdapter(WGpuAdapter adapter, void *userData)
{
  wgpu_adapter_request_device_async_simple(adapter, ObtainedWebGpuDevice);
}

int main()
{
  navigator_gpu_request_adapter_async_simple(ObtainedWebGpuAdapter);
}
