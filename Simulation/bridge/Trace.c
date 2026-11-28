/*
    Trace.c -- implementation of the contract layer.

    Hot path cost: one indirect call plus two assignments. No heap, no file IO,
    no formatting. Trace_Record returns immediately when no sink is registered,
    so instrumentation can stay in the code permanently at zero cost.
*/

#include "Trace.h"

static TraceValueSink g_value_sink;
static TraceStepSink g_step_sink;

/* Current step context, filled by Trace_BeginStep so call sites need no clock. */
static int g_current_step;
static float g_current_time;

static const char *const kMetricNames[TR_METRIC_COUNT] = {
    "body1.pos_x",
    "body1.pos_y",
    "body1.pos_z",
    "body1.dir_x",
    "body1.dir_y",
    "body1.dir_z",
    "body1.speed",
    "body1.step_dx",
    "body1.step_dy",
    "body1.step_dz",
    "pair.dist",
    "pair.hit",
    "body2.pos_x",
    "body2.pos_y",
    "body2.pos_z",
    "body2.speed"
};

TRACE_EXPORT void Trace_SetValueSink(TraceValueSink sink)
{
    g_value_sink = sink;
}

TRACE_EXPORT void Trace_SetStepSink(TraceStepSink sink)
{
    g_step_sink = sink;
}

TRACE_EXPORT void Trace_Reset(void)
{
    g_current_step = 0;
    g_current_time = 0.0f;
}

TRACE_EXPORT void Trace_BeginStep(PhysicsTime *t)
{
    g_current_step = (int)t->total_steps;
    g_current_time = PhysicsTime_GetSeconds(t);

    if (g_step_sink != 0)
        g_step_sink(g_current_step, g_current_time);
}

TRACE_EXPORT void Trace_Record(int index, float value)
{
    if (g_value_sink == 0)
        return;
    if (index < 0 || index >= TR_METRIC_COUNT)
        return;

    g_value_sink(g_current_time, index, value);
}

TRACE_EXPORT const char *Trace_MetricName(int index)
{
    if (index < 0 || index >= TR_METRIC_COUNT)
        return "";
    return kMetricNames[index];
}

TRACE_EXPORT int Trace_MetricCount(void)
{
    return TR_METRIC_COUNT;
}
