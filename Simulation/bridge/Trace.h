#ifndef TRACE_H
#define TRACE_H

/*
    Trace.h -- the wire between C and Python.

    At the top of every step the driver calls Trace_BeginStep once, then calls
    Trace_Record(index, value) anywhere it likes; the value is handed to the sink
    Python registered. The sink signature is exactly the triple you asked for:
        (Time, index, number)  ->  (float time_s, int index, float value)

    Metric ids are defined here and nowhere else. Python reads the names back
    through Trace_MetricName, so the meaning of an index has a single home.
*/

#include "Physics.h"

#ifdef __cplusplus
extern "C" {
#endif

#if defined(_WIN32)
#define TRACE_EXPORT __declspec(dllexport)
#else
#define TRACE_EXPORT
#endif

/* Value row: at second time_s, metric #index currently holds value. */
typedef void (*TraceValueSink)(float time_s, int index, float value);

/* Frame header: once at the top of every step. Anchors the value rows to a step
   and lets Python know the previous step is finished. */
typedef void (*TraceStepSink)(int step, float time_s);

/* Metric table: the single source of truth. Adding a metric means touching this
   enum, the name table in Trace.c, and the record line in Sim_Entry.c. */
enum
{
    TR_BODY1_POS_X = 0,
    TR_BODY1_POS_Y,
    TR_BODY1_POS_Z,
    TR_BODY1_DIR_X,
    TR_BODY1_DIR_Y,
    TR_BODY1_DIR_Z,
    TR_BODY1_SPEED,
    TR_BODY1_STEP_DX,
    TR_BODY1_STEP_DY,
    TR_BODY1_STEP_DZ,
    TR_PAIR_DIST,
    TR_PAIR_HIT,
    TR_BODY2_POS_X,
    TR_BODY2_POS_Y,
    TR_BODY2_POS_Z,
    TR_BODY2_SPEED,
    TR_METRIC_COUNT
};

TRACE_EXPORT void Trace_SetValueSink(TraceValueSink sink);
TRACE_EXPORT void Trace_SetStepSink(TraceStepSink sink);
TRACE_EXPORT void Trace_Reset(void);
TRACE_EXPORT void Trace_BeginStep(PhysicsTime *t);
TRACE_EXPORT void Trace_Record(int index, float value);
TRACE_EXPORT const char *Trace_MetricName(int index);
TRACE_EXPORT int Trace_MetricCount(void);

#ifdef __cplusplus
}
#endif

#endif /* TRACE_H */
