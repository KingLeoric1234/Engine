#ifndef MATH_H
#define MATH_H

#define PI 3.1415926535897932384626433832795028841971
#define e 2.7182818284590452353602874713526624977572

// Triangle function.
double sine(double angle);
double cosine(float angle);
double tangent(double angle);
double arcsin(double value);
double arccos(double value);
double arctan(double value);

// Numerical calculation.
float integration(float step, float forhead_value, float after_value);
double sqrt(float number); // Power 2.
float abs(float number);

// Geometry.
// Distance.
float pp_distance(Vec3 pointer1, Vec3 pointer2);
// Vector transformation.
Vec3 Normalize(Vec3 Vector);
Vec3 add_vector(Vec3 vector1, Vec3 vector2);
Vec3 Numerical_Vector(Vec3 vector, float num);
#endif // MATH_H