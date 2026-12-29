#line 2 "MorphAnimNotify.cpp" // __FILE__ without the build machine's directories
#include "MorphAnimNotify.h"

FString UMorphAnimNotify::GetNotifyName_Implementation() const
{
	return EventName.IsNone() ? TEXT("MorphMarker") : EventName.ToString();
}
