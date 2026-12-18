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

#ifndef SRC_DLA_CHAINJOB_HPP_
#define SRC_DLA_CHAINJOB_HPP_

// BINARY FILE
#include <cstdio>
#include <cstring>
#include <fstream>
#include <map>
#include <string>
#include <utility>


#include "../common/timer.hpp"
#include "dla.hpp"
#include "util.hpp"

// what a process does about the checkpoint
namespace CHECKPOINT {
enum {
  NONE,         // no checkpoint file: starts a new run
  SUSPENDED,    // goes on with the run of the checkpoint file
  FINISHED,     // the run of the checkpoint file has been finished
  UNUSED,       // simulationtime <= 0: starts a new run without checkpoints
  INDEPENDENT,  // has its own parameters (runtype != 0)
  NSTATES
};
}  // namespace CHECKPOINT

void Simulation::BinaryIO() {
  // A checkpoint file is not created until the first save(): an empty one
  // left by a killed job could not be distinguished from a finished job.
  int state = CHECKPOINT::UNUSED;
  if (P.SIMTIME > 0.0) {
    CJOBFILE =
        P.OUTFILE + std::string(".") + tostring(I_PROC) + std::string(".cjob");
    cjobin.open(CJOBFILE.c_str(), std::ios::in | std::ios::binary);
    if (cjobin) {
      Serialize::load(cjobin, isEnd);
      state = isEnd ? CHECKPOINT::FINISHED : CHECKPOINT::SUSPENDED;
    } else {
      cjobin.close();
      state = CHECKPOINT::NONE;
    }
  }

  const bool in_step = check_checkpoint_states(state);

  if (state == CHECKPOINT::FINISHED) {
    std::cout << "This simulation has been finished. Remove " << CJOBFILE
              << " to run it again." << std::endl;
    cjobin.close();
    end_cjob();
  }
  isChainjob = (state == CHECKPOINT::SUSPENDED);
  if (isChainjob) {
    load();
    if (in_step) {
      check_checkpoint_progress();
    }
  }
}

// Stops all the processes unless they do the same about the checkpoint.
// They go different ways by the state (a new run waits for NCYC from rank 0,
// a suspended one goes on without it, a finished one waits in end_job()) and
// would wait for each other forever, e.g., when the number of processes is
// not that of the previous run.
//
// Returns whether the processes run in step with each other, i.e., none of
// them has its own parameters.  Otherwise nothing is required of them, as
// before, but all of them have to have their own parameters: the processes
// which think so and the others would not agree on what to do here.
//
// All the processes call this, whatever their parameters are.
bool Simulation::check_checkpoint_states(int state) {
#ifdef MULTI
  using namespace CHECKPOINT;
  const int mystate = (P.RUNTYPE == 0) ? state : INDEPENDENT;
  int mine[NSTATES] = {0};
  int counts[NSTATES] = {0};
  mine[mystate] = 1;
  MPI_Allreduce(mine, counts, NSTATES, MPI_INT, MPI_SUM, MPI_COMM_WORLD);
  if (counts[mystate] == N_PROC) {
    return mystate != INDEPENDENT;
  }
  if (I_PROC == 0) {
    std::cerr << "ERROR: the " << N_PROC
              << " processes are not in the same state about the checkpoint "
                 "files ("
              << P.OUTFILE << ".<rank>.cjob):\n"
              << "         " << counts[NONE] << " without the file,\n"
              << "         " << counts[SUSPENDED] << " with a suspended run,\n"
              << "         " << counts[FINISHED] << " with a finished run,\n"
              << "         " << counts[UNUSED]
              << " not using it (simulationtime <= 0),\n"
              << "         " << counts[INDEPENDENT]
              << " with their own parameters (runtype != 0).\n"
              << "       To go on with the previous run, use the number of "
                 "processes of that run. To start a new run, remove these "
                 "files."
              << std::endl;
  }
  cjobin.close();
  // all the processes come here
  end_job(1);
  return false;  // not reached
#else
  (void)state;
  return false;
#endif
}

// Stops all the processes unless their checkpoint files are of the same
// point of a run.  All of them are saved at the same point
// (simtime_exceeded()), but the files of a run with fewer processes are left
// when that run is suspended again: the processes would then finish at
// different times, and the last collective operations would not match.
//
// All the processes call this after load(), when they run in step.
void Simulation::check_checkpoint_progress() {
#ifdef MULTI
  const int N = 4;
  int mine[N] = {P.NCYC, ISETstart, IMCSDstart, IMCSstart};
  int lo[N];
  int hi[N];
  MPI_Allreduce(mine, lo, N, MPI_INT, MPI_MIN, MPI_COMM_WORLD);
  MPI_Allreduce(mine, hi, N, MPI_INT, MPI_MAX, MPI_COMM_WORLD);
  bool same = true;
  for (int i = 0; i < N; ++i) {
    same = same && (lo[i] == hi[i]);
  }
  if (same) {
    return;
  }
  if (I_PROC == 0) {
    std::cerr << "ERROR: the checkpoint files (" << P.OUTFILE
              << ".<rank>.cjob) of the " << N_PROC
              << " processes are not of the same point of a run: the sets "
                 "done are from "
              << lo[1] << " to " << hi[1] << ".\n"
              << "       Some of them may be of a run with another number of "
                 "processes. Remove these files to start a new run."
              << std::endl;
  }
  cjobin.close();
  // all the processes come here
  end_job(1);
#endif
}

bool Simulation::save() {
  using Serialize::save;
  // Write to a temporary file and rename over the previous checkpoint
  // only after a successful write, so that a crash during save() cannot
  // destroy the only existing checkpoint.
  const std::string tmpfile = CJOBFILE + ".tmp";
  cjobout.open(tmpfile.c_str(), std::ios::out | std::ios::binary);

  save(cjobout, isEnd);
  save(cjobout, P.NCYC);
  save(cjobout, ISET);
  save(cjobout, IMCSD);
  save(cjobout, IMCS);

  save(cjobout, RND);

  int NSEG_ = P.NSEGMAX - TheSegmentPool.count();
  save(cjobout, NSEG_);

  int NSEG_count = 0;
  for (int site_ = 0; site_ < LAT.NSITE; site_++) {
    int nsegment_site = LAT.S(site_).count();
    save(cjobout, nsegment_site);

    Site::iterator itp(LAT.S(site_));
    while (!(++itp).atOrigin()) {
      Segment &S = *itp;
      int ID_ = S.id();
      int VID_0 = S.V(0).id();
      int VID_1 = S.V(1).id();
      int val_ = S.X();

      save(cjobout, ID_);
      save(cjobout, VID_0);
      save(cjobout, VID_1);
      save(cjobout, val_);
      ++NSEG_count;
    }
  }
  if ((NSEG_) != NSEG_count) {
    std::cout << "ERROR: We can't keep all segments." << std::endl;
    util::exit_all_processes(1);
  }

  // -1 means warm's tail
  int NVER_ = P.NVERMAX - TheVertexPool.count() - LAT.NSITE - 1;
  save(cjobout, NVER_);
  int NVER_count = 0;
  for (int interaction_ = 0; interaction_ < LAT.NINT; interaction_++) {
    int nvertex_interaction = LAT.I(interaction_).count();
    save(cjobout, nvertex_interaction);
    Interaction::iterator itp(LAT.I(interaction_));
    while (!(++itp).atOrigin()) {
      Vertex &V = *itp;
      int ID_ = V.id();
      double TIME_ = V.time();
      int VPID_ = V.type();
      int NLEG_ = V.NLEG();

      save(cjobout, ID_);
      save(cjobout, TIME_);
      save(cjobout, VPID_);
      save(cjobout, NLEG_);

      for (int leg = 0; leg < NLEG_; leg++) {
        int SID_ = V.S(leg).id();
        save(cjobout, SID_);
      }
      ++NVER_count;
    }
  }
  if ((NVER_) != NVER_count) {
    std::cout << "ERROR: We can't keep all vertices." << std::endl;
    util::exit_all_processes(1);
  }

  int NVER_term = LAT.NSITE;
  save(cjobout, NVER_term);
  NVER_count = 0;
  for (int site_ = 0; site_ < LAT.NSITE; site_++) {
    Vertex &V = LAT.S(site_).getVterm();
    int ID_ = V.id();
    double TIME_ = V.time();
    int VPID_ = V.type();
    int NLEG_ = V.NLEG();

    save(cjobout, ID_);
    save(cjobout, TIME_);
    save(cjobout, VPID_);
    save(cjobout, NLEG_);

    for (int leg = 0; leg < NLEG_; leg++) {
      int SID_ = V.S(leg).id();
      save(cjobout, SID_);
    }
    ++NVER_count;
  }  // terminal vertices
  if (NVER_term != NVER_count) {
    std::cout << "ERROR: We can't keep all vertices." << std::endl;
    util::exit_all_processes(1);
  }

  int NVER_used = TheVertexPool.number_of_used_elements();
  save(cjobout, NVER_used);
  int NSEG_used = TheSegmentPool.number_of_used_elements();
  save(cjobout, NSEG_used);

  MSR.save(cjobout);
  sf.save(cjobout);
  cf.save(cjobout);
  ck.save(cjobout);

  cjobout.flush();
  if (!cjobout) {
    std::cout << "ERROR: failed to write checkpoint file " << tmpfile
              << "; keeping the previous checkpoint." << std::endl;
    cjobout.close();
    std::remove(tmpfile.c_str());
    return false;
  }
  cjobout.close();
  if (std::rename(tmpfile.c_str(), CJOBFILE.c_str()) != 0) {
    std::cout << "ERROR: failed to replace checkpoint file " << CJOBFILE
              << std::endl;
    return false;
  }
  return true;
}

void Simulation::load() {
  using Serialize::load;

  // new segmentID -> old vertex IDs
  std::map<int, std::pair<int, int> > newID2V;
  // old segmentID -> new segment address
  std::map<int, Segment *> oldID_S;
  // old vertexID -> new vertex address
  std::map<int, Vertex *> oldID_V;

  // isEnd has been read in BinaryIO()
  load(cjobin, P.NCYC);
  load(cjobin, ISETstart);
  load(cjobin, IMCSDstart);
  load(cjobin, IMCSstart);

  load(cjobin, RND);

  int NSEG_ = load<int>(cjobin);
  int NSEG_count = 0;
  for (int site_ = 0; site_ < LAT.NSITE; site_++) {
    int nsegment_site = load<int>(cjobin);
    Segment &S0 = LAT.S(site_).first();
    for (int nseg_ = 1; nseg_ < nsegment_site; nseg_++) {
      Segment &S1 = TheSegmentPool.pop();
      S1.BareSegment::init();
      S1.setONSITE(&LAT.S(site_));
      S0.insert_after(S1);
    }

    Site::iterator itp(LAT.S(site_));
    while (!(++itp).atOrigin()) {
      Segment &S = *itp;
      int ID_ = load<int>(cjobin);
      oldID_S.insert(std::map<int, Segment *>::value_type(ID_, (&S)));

      int VID_0 = load<int>(cjobin);
      int VID_1 = load<int>(cjobin);

      std::pair<int, int> VID2(VID_0, VID_1);
      newID2V.insert(
          std::map<int, std::pair<int, int> >::value_type(S.id(), VID2));

      int val_ = load<int>(cjobin);
      S.BareSegment::setX(val_);
      ++NSEG_count;
    }
  }
  if ((NSEG_) != NSEG_count) {
    std::cout << "ERROR: We can't read all segments." << std::endl;
    util::exit_all_processes(1);
  }

  int NVER_ = load<int>(cjobin);
  int NVER_count = 0;
  for (int interaction_ = 0; interaction_ < LAT.NINT; interaction_++) {
    int nvertex_interaction = load<int>(cjobin);
    Vertex &V0 = LAT.I(interaction_).first();
    for (int nver_ = 0; nver_ < nvertex_interaction; nver_++) {
      Vertex &V1 = TheVertexPool.pop();
      V1.setONINTERACTION(&LAT.I(interaction_));
      V0.insert_after(V1);
    }
    Interaction::iterator itp(LAT.I(interaction_));
    while (!(++itp).atOrigin()) {
      Vertex &V = *itp;
      int ID_ = load<int>(cjobin);
      oldID_V.insert(std::map<int, Vertex *>::value_type(ID_, (&V)));

      double TIME_ = load<double>(cjobin);
      int VPID_ = load<int>(cjobin);

      if (VPID_ == VTYPE::UNDEF) {
        std::cout << "VPID_<------------------" << VPID_ << std::endl;
      } else {
        V.BareVertex::init(TIME_, ALG.getVertexProperty(VPID_));
      }
      int NLEG_ = load<int>(cjobin);
      if (VPID_ == VTYPE::UNDEF) {
        std::cout << "NLEG_" << NLEG_ << std::endl;
      }
      for (int leg = 0; leg < NLEG_; leg++) {
        int SID_ = load<int>(cjobin);
        std::map<int, Segment *>::iterator sit = oldID_S.find(SID_);
        if (sit == oldID_S.end()) {
          std::cout << "ERROR: broken checkpoint (unknown segment ID " << SID_
                    << ")." << std::endl;
          util::exit_all_processes(1);
        }
        V.setS(leg, *(sit->second));
      }
      ++NVER_count;
    }
  }
  if ((NVER_) != NVER_count) {
    std::cout << "ERROR: We can't read all vertices." << std::endl;
    util::exit_all_processes(1);
  }

  int NVER_term = load<int>(cjobin);
  NVER_count = 0;
  for (int site_ = 0; site_ < LAT.NSITE; site_++) {
    Vertex &V = LAT.S(site_).getVterm();
    int ID_ = load<int>(cjobin);
    oldID_V.insert(std::map<int, Vertex *>::value_type(ID_, (&V)));

    double TIME_ = load<double>(cjobin);
    int VPID_ = load<int>(cjobin);
    if (VPID_ != VTYPE::UNDEF) {
      std::cout << "ERROR: We don't read vertices which should be Terminal."
                << std::endl;
      util::exit_all_processes(1);
    }
    int NLEG_ = load<int>(cjobin);
    for (int leg = 0; leg < NLEG_; leg++) {
      int SID_ = load<int>(cjobin);
      std::map<int, Segment *>::iterator sit = oldID_S.find(SID_);
      if (sit == oldID_S.end()) {
        std::cout << "ERROR: broken checkpoint (unknown segment ID " << SID_
                  << ")." << std::endl;
        util::exit_all_processes(1);
      }
      V.setS(leg, *(sit->second));
    }
    ++NVER_count;
  }  // terminal vertices
  if (NVER_term != NVER_count) {
    std::cout << "ERROR: We can't read all terminal vertices." << std::endl;
    util::exit_all_processes(1);
  }

  // set Segment._v
  for (int site_ = 0; site_ < LAT.NSITE; site_++) {
    Site::iterator itp(LAT.S(site_));
    while (!(++itp).atOrigin()) {
      Segment &S = *itp;
      int VID_0 = (newID2V.find(S.id())->second).first;
      int VID_1 = (newID2V.find(S.id())->second).second;
      std::map<int, Vertex *>::iterator vit0 = oldID_V.find(VID_0);
      std::map<int, Vertex *>::iterator vit1 = oldID_V.find(VID_1);
      if (vit0 == oldID_V.end() || vit1 == oldID_V.end()) {
        std::cout << "ERROR: broken checkpoint (unknown vertex ID "
                  << (vit0 == oldID_V.end() ? VID_0 : VID_1) << ")."
                  << std::endl;
        util::exit_all_processes(1);
      }
      S.BareSegment::setBottom(*(vit0->second));
      S.BareSegment::setTop(*(vit1->second));
    }
  }

  int NVER_used = load<int>(cjobin);
  TheVertexPool.set_n_of_used_elements(NVER_used);
  int NSEG_used = load<int>(cjobin);
  TheSegmentPool.set_n_of_used_elements(NSEG_used);

  MSR.load(cjobin);
  sf.load(cjobin);
  cf.load(cjobin);
  ck.load(cjobin);

  cjobin.close();
  oldID_V.clear();
  oldID_S.clear();
  newID2V.clear();
}

void Simulation::end_cjob() {
  cjobout.close();
  const std::string tmpfile = CJOBFILE + ".tmp";
  cjobout.open(tmpfile.c_str(), std::ios::out | std::ios::binary);  // reset
  Serialize::save(cjobout, isEnd);
  cjobout.close();
  std::rename(tmpfile.c_str(), CJOBFILE.c_str());
  std::cout << "Save checkpoint file and stop the simulation." << std::endl;
  end_job();
}

void Simulation::end_job(int status) {
  std::cout << cjob_timer.elapsed() << " seconds have passed." << std::endl;

#ifdef MULTI
  MPI_Barrier(MPI_COMM_WORLD);
  MPI_Finalize();
#endif
  exit(status);
}

#endif  // SRC_DLA_CHAINJOB_HPP_
