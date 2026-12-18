// DSQSS (Discrete Space Quantum Systems Solver)
// Copyright (C) 2018- The University of Tokyo
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU General Public License for more details.
//
// You should have received a copy of the GNU General Public License
// along with this program.  If not, see <http://www.gnu.org/licenses/>.

#ifndef SRC_COMMON_ABORT_ON_EXIT_H_
#define SRC_COMMON_ABORT_ON_EXIT_H_

#include <cstdio>
#include <cstdlib>
#include <exception>
#include <iostream>

#include "mpi.h"

namespace dsqss {

namespace detail {

inline bool& aborting() {
  static bool flag = false;
  return flag;
}

// whether there are other processes to be stopped
inline bool has_other_processes() {
  int initialized = 0;
  int finalized = 0;
  MPI_Initialized(&initialized);
  MPI_Finalized(&finalized);
  if (!initialized || finalized) {
    return false;
  }
  int size = 1;
  MPI_Comm_size(MPI_COMM_WORLD, &size);
  return size > 1;
}

inline void abort_at_exit() {
  if (aborting() || !has_other_processes()) {
    return;
  }
  aborting() = true;
  // MPI_Abort() may not come back to the rest of exit()
  std::cout.flush();
  std::fflush(NULL);
  MPI_Abort(MPI_COMM_WORLD, 1);
}

inline std::terminate_handler& previous_terminate_handler() {
  static std::terminate_handler handler = NULL;
  return handler;
}

inline void abort_at_terminate() {
  if (!aborting() && has_other_processes()) {
    aborting() = true;
    // what the default handler would have told
    try {
      std::exception_ptr e = std::current_exception();
      if (e) {
        std::rethrow_exception(e);
      }
      std::cerr << "ERROR: std::terminate() was called." << std::endl;
    } catch (const std::exception& ex) {
      std::cerr << "ERROR: uncaught exception: " << ex.what() << std::endl;
    } catch (...) {
      std::cerr << "ERROR: uncaught exception." << std::endl;
    }
    std::cout.flush();
    std::fflush(NULL);
    MPI_Abort(MPI_COMM_WORLD, 1);
  }
  if (previous_terminate_handler()) {
    previous_terminate_handler()();
  }
  std::abort();
}

}  // namespace detail

// Ends the program with the exit status `status`, stopping all the
// processes.  For the errors which only some of the processes may reach
// (e.g., an error of the file of a process): after exit() of a process
// alone, the others wait for it forever, unless the launcher stops them,
// which not all the launchers do (e.g., srun by default).
//
// Where all the processes reach the same error, they may call
// MPI_Finalize() and exit() instead.
[[noreturn]] inline void abort_all_processes(int status) {
  if (!detail::aborting() && detail::has_other_processes()) {
    detail::aborting() = true;
    // MPI_Abort() may not come back to the rest of exit()
    std::cout.flush();
    std::fflush(NULL);
    MPI_Abort(MPI_COMM_WORLD, status);
  }
  std::exit(status);
}

// Safety nets for the ends of a process which do not go through
// abort_all_processes(): make them stop the other processes, with the exit
// status 1.  Call this right after MPI_Init().
//
// - exit() without MPI_Finalize().  Prefer abort_all_processes():
//   MPI_Abort() is then called inside exit(), which the MPI standard neither
//   forbids nor supports, and an implementation whose MPI_Abort() calls
//   exit() again would do what the C standard leaves undefined.
// - std::terminate(), i.e., an uncaught exception, which does not go
//   through exit().
//
// Nothing is done for a single process (it ends as without this), nor after
// MPI_Finalize().
inline void install_abort_handlers() {
  std::atexit(detail::abort_at_exit);
  detail::previous_terminate_handler() =
      std::set_terminate(detail::abort_at_terminate);
}

}  // namespace dsqss

#endif  // SRC_COMMON_ABORT_ON_EXIT_H_
