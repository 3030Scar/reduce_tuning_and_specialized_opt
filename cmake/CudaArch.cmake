if(NOT CMAKE_CUDA_ARCHITECTURES)
  message(FATAL_ERROR "Set CMAKE_CUDA_ARCHITECTURES explicitly for reproducible builds.")
endif()
