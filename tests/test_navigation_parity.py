"""Behavioral replacements for the retired single-view API and Full v345–358 checks."""
import numpy as np
import pytest
from piriview_core.navigation.nav2 import Nav2NavigationCore
from piriview_core.navigation.geometry import Nav2PlaneGeometry,nearest_patient_plane,nearest_patient_plane_verified_cross_frame
from piriview_core.navigation.crosshair import pixel_to_patient,patient_to_pixel,locator_line_pixels


def test_boundaries_and_reset(image_case):
    c,_,_=image_case
    assert c.navigation.state(0).slice_index==0
    c.scroll(0,100);assert c.navigation.state(0).slice_index==11
    c.scroll(0,-100);assert c.navigation.state(0).slice_index==0
    c.set_slice(0,5);c.assign(0,1);assert c.navigation.state(0).slice_index==0
    c.clear_cell(0);c.scroll(0,1);assert not c.navigation.state(0).assigned


def test_independent_display_and_exact_sync(image_case):
    c,_,_=image_case;c.set_layout(4)
    c.assign(1,0);c.assign(2,0);c.orientation(2,'coronal')
    c.window_level(0,400,40);c.window_level(1,1500,-600)
    c.display(1,zoom=1.7,pan=(8,-3))
    other=c.navigation.state(2).snapshot()
    c.select_cell(0);c.scroll(1,3)
    assert c.active_cell_id()==0
    assert c.navigation.state(0).slice_index==3==c.navigation.state(1).slice_index
    assert c.navigation.state(2).snapshot()==other
    assert c.navigation.state(1).window_width==1500
    assert c.navigation.state(1).zoom==1.7
    assert c.navigation.state(0).window_width==400


def test_cross_series_patient_sync_and_mismatch(image_case):
    c,_,_=image_case;c.set_layout(2);c.assign(1,1)
    c.set_slice(0,7);assert c.navigation.state(1).slice_index==7
    uid=c.repository.uid(1)
    # Mutate only synthetic header geometry on disk, then invalidate caches.
    import pydicom
    for path in c.repository.series[uid]:
        ds=pydicom.dcmread(path);ds.FrameOfReferenceUID='2.25.123456789';ds.save_as(path,enforce_file_format=True)
    c.imaging.invalidate();c.set_slice(0,2)
    assert c.navigation.state(1).slice_index==7
    assert any('FrameOfReference' in notice for notice in c.notices)


def test_orientation_memory_and_display_isolation(image_case):
    c,_,_=image_case;c.set_slice(0,7);c.window_level(0,800,65)
    c.orientation(0,'coronal');c.set_slice(0,3);c.orientation(0,'sagittal');c.set_slice(0,2)
    c.orientation(0,'axial');assert c.navigation.state(0).slice_index==7
    c.orientation(0,'coronal');assert c.navigation.state(0).slice_index==3
    assert c.navigation.state(0).window_width==800


def test_crosshair_and_locators(image_case):
    c,_,_=image_case;c.set_layout(3);c.assign(1,0);c.assign(2,0)
    c.orientation(1,'coronal');c.orientation(2,'sagittal');c.set_slice(0,6)
    c.crosshair_enabled=True;c.locators_enabled=True
    c.place_crosshair(0,3,4)
    assert c.navigation.state(1).slice_index==4
    assert c.navigation.state(2).slice_index==3
    np.testing.assert_allclose(c.crosshair,(2.25,6,12))
    np.testing.assert_allclose(c.crosshair_pixel(0),(3,4))
    before=c.navigation.snapshot()
    np.testing.assert_allclose(c.locator_line(1),(0,5,7,5))
    assert c.navigation.snapshot()==before


def test_swap_preserves_entire_payload(image_case):
    c,_,_=image_case;c.set_layout(2);c.assign(1,1);c.window_level(1,900,-20);c.set_slice(1,8)
    c.display(1,zoom=2,pan=(3,4));context=c.navigation.context(1)
    c.swap(0,1)
    assert c.navigation.context(0)==context
    assert c.active_cell_id()==0


def test_remove_clears_all_affected_cells_and_reindexes(image_case):
    c,_,_=image_case;c.set_layout(4);c.assign(1,0);c.assign(2,2);c.assign(3,1)
    c.crosshair_enabled=True;c.place_crosshair(0,2,2)
    uid=c.repository.uid(0);c.remove_series(uid)
    assert not c.navigation.state(0).assigned and not c.navigation.state(1).assigned
    assert c.navigation.state(2).series_index==1 and c.navigation.state(3).series_index==0
    assert c.crosshair is None and uid not in c.repository.series
    assert c.frame(0) is None and c.frame(2).modality=='PT'


def test_pet_display_is_cell_local(image_case):
    c,_,_=image_case;c.set_layout(2);c.assign(1,2)
    before=c.navigation.context(0)
    c.pet_range(1,0,150);c.display(1,pet_colormap='Viridis');c.window_level(1,100,60)
    assert c.navigation.state(1).pet_min==10 and c.navigation.state(1).pet_max==110
    assert c.navigation.context(0)==before
    with pytest.raises(ValueError):c.pet_range(1,5,5)


def test_full_cross_frame_ct_pet_geometry_regression():
    # Numerical scenarios from tools/test_v346d_verified_cross_frame_ctpet_sync_static.py.
    source=[Nav2PlaneGeometry(i,(-250.,-250.,-1213.1801+2.79*i),(0,0,1),'FRAME-CT','CT') for i in range(100)]
    target=[Nav2PlaneGeometry(i,(-348.6328,-348.6328,-1215.05+2.8*i),(0,0,1),'FRAME-PT','PT') for i in range(100)]
    assert nearest_patient_plane(source[50],target)[0] is None
    index,distance,reason=nearest_patient_plane_verified_cross_frame(source[50],source,target)
    assert index is not None and distance<2 and reason.startswith('ok:')
    shifted=[Nav2PlaneGeometry(i,(-348.,-348.,-215.05+2.8*i),(0,0,1),'OTHER','PT') for i in range(100)]
    assert nearest_patient_plane_verified_cross_frame(source[50],source,shifted)[0] is None


@pytest.mark.parametrize('orientation,index,x,y,expected',[
    ('axial',2,5,2,(5,4,6)),('coronal',3,5,1,(5,6,6)),('sagittal',4,3,2,(4,6,3))])
def test_full_crosshair_roundtrip_regression(orientation,index,x,y,expected):
    # Full test_v356_nav2_crosshair_locators_static.py.
    from types import SimpleNamespace
    basis=SimpleNamespace(row_direction=(1,0,0),column_direction=(0,1,0),slice_normal=(0,0,1),row_spacing=2.,column_spacing=1.,rows=6,columns=8)
    points=[(0,0,3*i) for i in range(4)]
    patient=pixel_to_patient(basis,points,orientation,index,x,y)
    np.testing.assert_allclose(patient,expected)
    np.testing.assert_allclose(patient_to_pixel(basis,points,orientation,index,patient),(x,y))
