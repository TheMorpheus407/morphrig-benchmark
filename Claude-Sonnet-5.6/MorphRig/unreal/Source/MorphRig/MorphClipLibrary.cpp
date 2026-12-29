#line 2 "MorphClipLibrary.cpp" // __FILE__ without the build machine's directories
#include "MorphClipLibrary.h"

const FMorphClip* UMorphClipLibrary::Find(FName Id) const
{
	if (Index.Num() != Clips.Num())
	{
		Index.Reset();
		for (int32 i = 0; i < Clips.Num(); ++i)
		{
			Index.Add(Clips[i].Id, i);
		}
	}
	const int32* Found = Index.Find(Id);
	return Found ? &Clips[*Found] : nullptr;
}
